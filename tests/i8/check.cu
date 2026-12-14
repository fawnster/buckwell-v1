// Mock only the attribute request. Run the real compact kernel and compare to exact CPU products.
#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <cstdio>
#include <vector>
static int refused = 0;
#define cudaFuncSetAttribute(...) (++refused, cudaErrorInvalidValue)
#include "src/prefill/i8_gemm.cu"
#undef cudaFuncSetAttribute
#define CHECK(call) do { auto rc = (call); if (rc != cudaSuccess) { std::fprintf(stderr, "%d: %s\n", __LINE__,cudaGetErrorString(rc)); return 2; } } while (0)
int main() {
    using namespace basalt::prefill::i8;
    constexpr int R=256, K=512, LD=R+4;
    int bad=0, checked=0;
    for (int T : {9, 33, 65, 129, 257}) {
        int8_t *a, *w; float *out; int *scratch;
        CHECK(cudaMallocManaged(&a,plane_bytes(T,K)));
        CHECK(cudaMallocManaged(&w,plane_bytes(R,K)));
        CHECK(cudaMallocManaged(&out,T*LD*sizeof(float)));
        CHECK(cudaMalloc(&scratch,8*T*R*sizeof(int)));
        for (int i=0;i<T*K;i++) a[i]=(i*13+i/K)%37-18;
        for (int i=0;i<R*K;i++) w[i]=(i*17+i/K)%41-20;
        for (int t=0;t<T;t++) plane_scales(a,T,K)[t]=float(1+t%5)/16;
        for (int r=0;r<R;r++) plane_scales(w,R,K)[r]=float(1+r%3)/8;
        for (auto epi : {Epilogue::Store, Epilogue::Add, Epilogue::StoreBF16}) {
            std::fill(out,out+T*LD,2.f);
            const Segment seg{w,R,out,LD};
            gemm_segmented(&seg,1,K,a,T,epi,nullptr,scratch,8*T*R*sizeof(int));
            CHECK(cudaDeviceSynchronize());
            for (int t=0;t<T;t++) for (int r=0;r<R;r++) {
                int acc=0;
                for (int k=0;k<K;k++) acc+=a[t*K+k]*w[r*K+k];
                float ref=acc*plane_scales(a,T,K)[t]*plane_scales(w,R,K)[r];
                if (epi==Epilogue::Add) ref+=2.f;
                float value=out[t*LD+r];
                if (epi==Epilogue::StoreBF16) {
                    ref=__bfloat162float(__float2bfloat16_rn(ref));
                    value=__bfloat162float(reinterpret_cast<__nv_bfloat16*>(out)[t*LD+r]);
                }
                bad+=value!=ref; ++checked;
            }
        }
        CHECK(cudaFree(a)); CHECK(cudaFree(w)); CHECK(cudaFree(out)); CHECK(cudaFree(scratch));
    }
    std::printf("refused=%d checked=%d mismatches=%d\n",refused,checked,bad);
    return !refused || bad ? 1 : 0;
}
