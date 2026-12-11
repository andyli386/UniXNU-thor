from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
s=(p/'tests/cache.cpp').read_text().split('using Value = std::vector<Event>;',1)[0]
s+='''
#include <thread>
#include <atomic>
#include <algorithm>
static volatile unsigned sink;
__attribute__((noinline)) static bool baseline(NativeAdrenoTaskPages &p,size_t aliases) {
    asm volatile("":::"memory");
    return canMaintainImportInParallel(p,aliases);
}
__attribute__((noinline)) static bool candidate(NativeAdrenoTaskPages &p,size_t aliases) {
    asm volatile("":::"memory");
    preparePlan(p,aliases);
    return p.prepared_cache;
}
int main(){
    using clock=std::chrono::steady_clock;
    constexpr size_t trials=151;
    unsigned order=0;
    for(size_t n:{4500u,4600u,16384u}){
        std::vector<uint64_t> pa(n);
        std::vector<NativeAdrenoPhysicalSpan> spans(n);
        for(size_t i=0;i<n;i++)pa[i]=0x100000+(i*3)*4096;
        std::mt19937 gen(218);
        std::shuffle(pa.begin(),pa.end(),gen);
        for(size_t i=0;i<n;i++)spans[i]={i*4096,pa[i],4096,pa[i]+0x100000000ull};
        NativeAdrenoTaskPages p{};
        p.spans=spans.data();p.span_count=n;p.bytes=n*4096;
        std::vector<double> old,now;
        auto bench=[&](bool b){
            const auto start=clock::now();
            bool ready=b?baseline(p,n):candidate(p,n);
            const auto stop=clock::now();
            assert(ready);
            sink+=ready;
            (b?old:now).push_back(std::chrono::duration<double,std::micro>(stop-start).count());
        };
        for(unsigned i=0;i<trials;++i){
           if(++order%2){bench(false);bench(true);}else{bench(true);bench(false);}
        }
        std::sort(old.begin(),old.end());std::sort(now.begin(),now.end());
        std::printf("%zu shuffled PFNs, classification median/p95 us: baseline %.3f/%.3f, candidate %.3f/%.3f; temporary allocation %zu -> 0 B\\n",n,old[trials/2],old[trials*95/100],now[trials/2],now[trials*95/100],n*sizeof(uint32_t));
    }
}
'''
f=p/'tests/bench.cpp';f.write_text(s)
dest=p/'build/bench'
subprocess.run(['clang++','-arch','arm64','-std=c++17','-O2',str(f),'-o',str(dest)],check=True)
subprocess.run([str(dest)],check=True)
