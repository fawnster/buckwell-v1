// Production device kernels and actual launchers, one process per tier because flags are cached.
#include "dec_moe_prelude.cuh"
#include "dec_moe_peer.hpp"
#include "dec_moe_kernels.cuh"
#include "route_host.inc"
#include <cmath>
#include <string>
#include <vector>
#define TRY_GPU(x) do { cudaError_t ec_=(x); if(ec_!=cudaSuccess){std::fprintf(stderr,"line %d: %s\n",__LINE__,cudaGetErrorString(ec_));std::exit(2);} } while(0)
template<class V> V* alloc_route(size_t n=1){ V* p=nullptr; TRY_GPU(cudaMalloc(&p,sizeof(V)*n)); TRY_GPU(cudaMemset(p,0,sizeof(V)*n)); return p; }
int main(int argc,char** argv){
    using namespace basalt::kernels;
    std::string tier=argc==2?argv[1]:"";
    const bool fast=tier=="fast", bal=tier=="balanced", full=tier=="full8";
    const bool raw=tier=="raw";
    if(!(fast||bal||full||raw)){std::fprintf(stderr,"usage: ./check full8|balanced|fast|raw\n");return 2;}
    // Relevant start-qwen4.sh --exp values; production dec_moe_host.cuh handles layers/thresholds/launch.
    auto &f=basalt::core::diagnostics().exp;
    f["router_dm_sk"]=2; f["route_edge_layers"]=5;
    f["route_min_keep"]=fast?3:bal?5:8; f["route_edge_keep"]=fast?4:bal?6:8;
    f["route_hard_min"]=fast?3:bal?5:8; f["route_edge_hard_min"]=fast?4:bal?6:8;
    f["route_win_mass_milli"]=fast?250:0; f["route_topp_milli"]=fast?860:bal?900:0;
    f["route_miss_max_w_milli"]=fast?180:bal?120:0; f["q4_vram_bonus_milli"]=fast?160:0;
    f["q4_vram_tail_bonus_milli"]=fast?300:0; // remaining edge flags default zero
    if(raw) { f.clear(); f["router_dm_sk"]=2; }
    cudaDeviceProp prop{}; TRY_GPU(cudaGetDeviceProperties(&prop,0));
    std::printf("GPU=%s tier=%s tail_skip=%d min=%.0f hard=%.0f edge=%.0f\n",prop.name,tier.c_str(),full?0:bal?5:3,raw?3.:f["route_min_keep"],raw?3.:f["route_hard_min"],raw?3.:f["route_edge_keep"]);
    constexpr int E=256, W=2048;
    std::vector<uint8_t> weights(E*W); std::vector<uint16_t> acts(2*W);
    float scales[E], logits[2*E]; acts[0]=acts[W+1]=0x3f80; // bf16 +1; two independent one-hot vectors
    for(int e=0;e<E;e++){
        scales[e]=e<9?10.0f-0.1f*e:10.0f;
        for(int t=0;t<2;t++){
            const bool pos=e>=t&&e<t+8; // row 0 selects IDs 0..7; row 1 selects 1..8
            weights[e*W+t]=pos?0x38:0xb8; // E4M3 +1 or -1
            logits[t*E+e]=pos?scales[e]:-scales[e];
        }
    }
    auto w=alloc_route<uint8_t>(E*W); auto x=alloc_route<uint16_t>(2*W);
    auto sc=alloc_route<float>(E); auto lg=alloc_route<float>(2*E); auto sk=alloc_route<float>(2*16*E);
    auto res=alloc_route<int32_t>(E);
    TRY_GPU(cudaMemcpy(w,weights.data(),E*W,cudaMemcpyHostToDevice)); TRY_GPU(cudaMemcpy(x,acts.data(),4*W,cudaMemcpyHostToDevice));
    TRY_GPU(cudaMemcpy(sc,scales,sizeof(scales),cudaMemcpyHostToDevice)); TRY_GPU(cudaMemcpy(lg,logits,sizeof(logits),cudaMemcpyHostToDevice));
    DmRouteArgs a{}; a.n_embd=W; a.k=8; a.n_expert=E; a.mode=1; a.norm_topk=true; a.tail_skip=full?0:bal?5:3;
    a.plan=alloc_route<DmPlan>(); a.res0=res; a.cache_base=alloc_route<uint8_t>(E*16); a.blob=16;
    a.ctr=alloc_route<unsigned>(); a.ids_out=alloc_route<int32_t>(16); a.weights_out=alloc_route<float>(16); a.route_counts=alloc_route<unsigned long long>(8);
    int bad=0, floors=0, mins=0, gaps=0;
    struct Case {const char* name; int layer,hits,rows; bool no_tail=false;};
    const Case cases[]={{"sparse",20,1,1},{"no-tail",20,1,1,true},{"edge",0,1,1},{"left",4,1,1},{"innerL",5,1,1},{"innerR",34,1,1},
                        {"right",35,1,1},{"last",39,1,1},{"no-hit",20,0,1},{"all-hit",20,8,1},{"edge-hit",39,8,1},{"shared",20,1,2}};
    for(int fp=1;fp>=0;--fp) for(auto c:cases){
        if(full && c.no_tail) continue;
        a.tail_skip=(full||c.no_tail)?0:bal?5:3;
        int32_t residency[E]; for(int e=0;e<E;e++)residency[e]=e<c.hits?e:-1;
        TRY_GPU(cudaMemcpy(res,residency,sizeof(residency),cudaMemcpyHostToDevice));
        TRY_GPU(cudaMemset(a.route_counts,0,64)); TRY_GPU(cudaMemset(a.ctr,0,4));
        TRY_GPU(cudaMemset(a.plan,0xff,sizeof(DmPlan))); TRY_GPU(cudaMemset(a.ids_out,0xfe,64)); TRY_GPU(cudaMemset(a.weights_out,0xff,64));
        a.layer=c.layer; a.n_tok=c.rows; a.logits=fp?nullptr:lg; a.logits_sk=fp?sk:nullptr;
        if(fp) dec_moe_router_fp8_route(w,sc,nullptr,nullptr,x,nullptr,a,nullptr,false);
        else dec_moe_route(a,nullptr);
        TRY_GPU(cudaDeviceSynchronize());
        DmPlan plan{}; int32_t ids[16]; float wt[16]; unsigned long long counts[8];
        TRY_GPU(cudaMemcpy(&plan,a.plan,sizeof(plan),cudaMemcpyDeviceToHost)); TRY_GPU(cudaMemcpy(ids,a.ids_out,sizeof(ids),cudaMemcpyDeviceToHost));
        TRY_GPU(cudaMemcpy(wt,a.weights_out,sizeof(wt),cudaMemcpyDeviceToHost)); TRY_GPU(cudaMemcpy(counts,a.route_counts,sizeof(counts),cudaMemcpyDeviceToHost));
        int total=0, gpu=0;
        std::printf("%-6s %-8s L=%2d hits0=%d",fp?"FP8-S2":"logits",c.name,c.layer,c.hits);
        for(int t=0;t<c.rows;t++){
            int n=0; float mass=0; std::printf(" ids%d=",t);
            for(int i=t*8;i<t*8+8;i++){
                const int id=ids[i]; std::printf("%c",id==-1?'-':(id>=0&&id<10?'0'+id:'?'));
                if(id>=0){++n;mass+=wt[i];gpu+=id<c.hits;}
                if(id < -1 || id>=E || (id>=0 && id!=i%8+t) || (id<0?wt[i]!=0.f:!(wt[i]>0&&std::isfinite(wt[i]))) || plan.kind[i]!=(id<0?-2:id<c.hits?0:-1)) ++bad;
            }
            const int floor_n=raw?3:(int)f[(c.layer>=5 && c.layer<35)?"route_hard_min":"route_edge_hard_min"];
            const int min_n=raw?3:(int)f[(c.layer>=5 && c.layer<35)?"route_min_keep":"route_edge_keep"];
            std::printf(" kept=%d/8 min=%d hard=%d mass=%.4f%s%s",n,min_n,floor_n,mass,n<min_n?" BELOW_MIN_KEEP":"",n<floor_n?" BELOW_HARD_MIN":"");
            if(n<floor_n)++floors;
            if(n<min_n)++mins;
            if((c.no_tail||c.hits==8) && n<min_n)++bad;
            if((full||c.no_tail||c.hits==8) && (n!=8 || std::fabs(mass-1.f)>0.0001f))++bad;
            if(!full && !c.no_tail && c.hits==1 && c.rows==1 && n==8) ++bad;
            if(raw && !c.no_tail && c.rows==1 && c.hits==0 && n!=3) ++bad;
            if(!raw && !full && c.layer>=5 && c.layer<35 && mass+0.0001f<(bal?0.90f:0.86f)) ++bad;
            // Row zero's last expert is protected by a higher rank in row one.
            if(!raw && c.rows==2 && t==0 && ids[7]!=7) ++bad;
            total+=n;
        }
        const int dropped=c.rows*8-total; const bool gap=a.tail_skip && counts[2]!=(unsigned long long)dropped;
        if(plan.counts[1]!=gpu || plan.counts[2]!=0 || plan.counts[3]!=total-gpu)++bad;
        if(a.tail_skip){
            if(counts[0]!=(unsigned long long)(8*c.rows) || counts[1]!=(unsigned long long)(8*c.rows-c.hits) || counts[2]>counts[1])++bad;
        } else if(counts[0]||counts[1]||counts[2])++bad;
        if(gap)++gaps;
        std::printf(" plan_gpu/cpu=%d/%d ctr_entries/misses/drops=%llu/%llu/%llu actual_drops=%d%s\n",plan.counts[1],plan.counts[3],counts[0],counts[1],counts[2],dropped,gap?" COUNTER_MISMATCH":a.tail_skip?"":" COUNTER_DISABLED");
    }
    std::printf("%s control_errors=%d below_min_keep_rows=%d below_hard_min_rows=%d count_gaps=%d\n",tier.c_str(),bad,mins,floors,gaps);
    TRY_GPU(cudaDeviceReset()); return bad?2:(mins||floors||gaps?1:0);
}
