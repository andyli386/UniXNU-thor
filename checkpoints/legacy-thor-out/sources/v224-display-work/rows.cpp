#include <arm_neon.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <vector>
#include <thread>
#include <random>
using U=uint32_t;
#include "rows.inc"
using Row=void(*)(const U*, U*);
template<int UNROLL,int PREFETCH,bool STREAM>
__attribute__((noinline)) void candidate(const U* row, U* panel) {
    auto alpha = vdupq_n_u32(0xff000000u);
    for(int x=0;x<1440;x+=16*UNROLL) {
        if constexpr(PREFETCH) {if(x+PREFETCH<1440) __builtin_prefetch(row+x+PREFETCH,0,0);}
#pragma clang loop unroll(full)
        for(int s=0;s<UNROLL*4;s++) {
            auto out=vorrq_u32(vld1q_u32(row+x+4*s),alpha);
            if constexpr(STREAM) __builtin_nontemporal_store(out,reinterpret_cast<uint32x4_t*>(panel+x+4*s));
            else vst1q_u32(panel+x+4*s,out);
        }
    }
}
struct Path {const char* label;Row draw;};
int main(int argc,char**argv) {
 int stride=argc>1?atoi(argv[1]):1472, threads=argc>2?atoi(argv[2]):4;
 std::vector<U> src(3*stride*3200+32),dst(1440*3200+32,0x12345678),ref(dst);
 std::mt19937 random{42}; for(auto& p:src)p=random();
 auto *base=src.data()+4; auto *panel=dst.data()+4, *expected=ref.data()+4;
 Path paths[]={{"base",drawThorNativeRow},{"unroll2",candidate<2,0,false>},{"unroll5",candidate<5,0,false>},{"prf",candidate<2,128,false>},{"stream",candidate<2,0,true>},{"prf_stream",candidate<2,128,true>}};
 std::vector<double> samples[6];
 for(int round=0;round<36;round++) {
     int first=round%3; auto *source=base+first*3200*stride;
     for(int y=0;y<3200;y++)for(int x=0;x<1440;x++)expected[y*1440+x]=source[y*stride+x]|0xff000000;
     for(int k=0;k<6;k++) {
         int i=(k+round)%6; auto draw=paths[i].draw;
         std::vector<std::thread> workers;
         auto work=[&](int n) {for(int y=3200*n/threads;y<3200*(n+1)/threads;y++)draw(source+y*stride,panel+y*1440);};
         auto a=std::chrono::steady_clock::now();
         for(int n=1;n<threads;n++)workers.emplace_back(work,n);
         work(0);for(auto& worker:workers)worker.join();
         auto b=std::chrono::steady_clock::now();
         if (memcmp(dst.data(),ref.data(),dst.size()*sizeof(U)))return 1;
         if(round>=6)samples[i].push_back(std::chrono::duration<double,std::micro>(b-a).count());
     }
 }
 for(int i=0;i<6;i++){auto& s=samples[i];std::sort(s.begin(),s.end());printf("%s %d %d median_us=%.1f p90_us=%.1f\n",paths[i].label,stride,threads,s[s.size()/2],s[s.size()*9/10]);}
}
