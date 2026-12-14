// Include the original TU, not a copy of the kernels. No engine or model needed.
#include "src/kernels/cuda/gqa_attn.cu"
#include <vector>
#include <cmath>
#include <random>
#include <algorithm>
#define OK(x) do { cudaError_t e_=(x); if(e_!=cudaSuccess){std::fprintf(stderr,"line %d: %s\n",__LINE__,cudaGetErrorString(e_));std::exit(2);} } while(0)
int main() {
    using namespace basalt::kernels;
    constexpr int T=8,H=16,K=2,D=128,S=24,C=2112,N=T*H*D;
    cudaDeviceProp prop{}; OK(cudaGetDeviceProperties(&prop,0));
    std::printf("%s sm_%d%d, default far.at=%lld\n",prop.name,prop.major,prop.minor,(long long)KvFar{}.at);
    basalt::core::diagnostics().exp={{"df2_attn_fused",0},{"df2_attn_ntl4_w8",0},{"df2_attn_ntl4_splits",S},{"df2_attn_ntl4",1},{"df2_attn_splits",11},{"df2_attn_merge_2d",1}};
    const size_t bytes=4*gqa_decode_scratch_floats(C+64,T,H,D);
    float *q,*p; uint16_t *k,*v,*out; int32_t* pos;
    OK(cudaMalloc(&q,N*4)); OK(cudaMalloc(&p,bytes)); OK(cudaMalloc(&pos,4));
    OK(cudaMalloc(&k,C*K*D*2)); OK(cudaMalloc(&v,C*K*D*2)); OK(cudaMalloc(&out,N*2));
    OK(cudaMemset(q,0,N*4)); OK(cudaMemset(k,0,C*K*D*2));
    // Zero Q/K, constant V by channel: attention must give 1 or 2 for every valid causal row.
    std::vector<uint16_t> values(C*K*D), got(N);
    for(int i=0;i<C*K*D;i++) values[i]=(i%D<64)?0x3c00:0x4000; // fp16
    OK(cudaMemcpy(v,values.data(),values.size()*2,cudaMemcpyHostToDevice));
    int failures=0;
    // Compare nonuniform data against a double-precision CPU softmax, including a wrapped window.
    std::mt19937 rng(301);
    auto sample=[&]() { return (int(rng()%129)-64)/64.f; };
    std::vector<float> query(N), keys(C*K*D), vals(C*K*D);
    std::vector<__half> half_k(C*K*D), half_v(C*K*D);
    for(auto& x:query) x=sample();
    for(int i=0;i<C*K*D;i++) {
        keys[i]=sample(); vals[i]=sample();
        half_k[i]=__float2half(keys[i]); half_v[i]=__float2half(vals[i]);
    }
    for(int offset : {0,760,1,27,91,769,2129}) {
        const bool varied=offset!=0 && offset!=760;
        std::vector<double> ref(N);
        if(varied) {
            OK(cudaMemcpy(q,query.data(),N*4,cudaMemcpyHostToDevice));
            OK(cudaMemcpy(k,half_k.data(),C*K*D*2,cudaMemcpyHostToDevice));
            OK(cudaMemcpy(v,half_v.data(),C*K*D*2,cudaMemcpyHostToDevice));
            for(int t=0;t<T;t++) for(int h=0;h<H;h++) {
                const int b=(t*H+h)*D;
                double den=0;
                for(int j=std::max(0,offset+t-2047);j<=offset+t;j++) {
                    const int z=((j%C)*K+h/(H/K))*D;
                    double dot=0;
                    for(int d=0;d<D;d++) dot+=query[b+d]*keys[z+d];
                    double p=std::exp(dot/std::sqrt(double(D)));
                    den+=p;
                    for(int d=0;d<D;d++) ref[b+d]+=p*vals[z+d];
                }
                for(int d=0;d<D;d++) ref[b+d]/=den;
            }
        }
        OK(cudaMemcpy(pos,&offset,4,cudaMemcpyHostToDevice));
        GqaWindowSeg g{}; g.k_cache=k; g.v_cache=v; g.T=T; g.hi=T; g.cap=C; g.window=2048; g.pos_dev=pos; g.causal=true;
        DecSegs a{}; a.row0[1]=T; a.kc[0]=(const __half*)k; a.vc[0]=(const __half*)v;
        a.r[0].pos_dev=pos; a.r[0].window=2048; a.r[0].hi=T; a.r[0].cap=C; a.r[0].causal=1;
        for(int w : {0,4,8}) {
            OK(cudaMemset(out,0xff,2*N)); OK(cudaMemset(p,0xff,bytes)); // NaN in both output and partials
            if(!w) gqa_window_attn_segs(q,H,K,D,&g,1,p,C+64,nullptr,nullptr,true,out);
            else if(w==4) {
                constexpr int n=sizeof(Df2Ntl4Smem<D>);
                OK(cudaFuncSetAttribute(decode_df2_tc_fused_ntl4_kernel<D>,cudaFuncAttributeMaxDynamicSharedMemorySize,n));
                decode_df2_tc_fused_ntl4_kernel<D><<<dim3(S,K),128,n>>>(q,H,K,a,1.44269504f/sqrtf(D),p,out);
            } else {
                constexpr int n=sizeof(Df2Ntl4W8Smem<D>);
                OK(cudaFuncSetAttribute(decode_df2_tc_fused_ntl4_w8_kernel<D>,cudaFuncAttributeMaxDynamicSharedMemorySize,n));
                decode_df2_tc_fused_ntl4_w8_kernel<D><<<dim3(S,K),256,n>>>(q,H,K,a,1.44269504f/sqrtf(D),p,out);
            }
            OK(cudaGetLastError()); OK(cudaDeviceSynchronize()); OK(cudaMemcpy(got.data(),out,N*2,cudaMemcpyDeviceToHost));
            int lo=0,hi=0;
            for(int i=0;i<N;i++) {
                float y=__bfloat162float(__ushort_as_bfloat16(got[i]));
                // BF16 roundoff plus half-precision query scaling / MMA probabilities.
                bool bad=varied ? (!std::isfinite(y) || std::abs(y-ref[i])>0.004) : got[i]!=(i%D<64?0x3f80:0x4000);
                if(i%D<64) lo+=bad; else hi+=bad;
            }
            std::printf("%s cells=%d bad_lo=%d/%d bad_hi=%d/%d first=%04x,%04x\n",w==0?"normal":w==4?"forced-W4":"forced-W8",offset+T,lo,N/2,hi,N/2,(unsigned)got[0],(unsigned)got[64]);
            failures+=lo+hi;
        }
    }
    OK(cudaFree(out)); OK(cudaFree(k)); OK(cudaFree(v)); OK(cudaFree(q)); OK(cudaFree(p)); OK(cudaFree(pos));
    return failures?1:0;
}
