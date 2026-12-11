from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
s=(p/'tests/cache.cpp').read_text().split('using Value = std::vector<Event>;',1)[0]
s='#include <atomic>\n#include <thread>\n#include <cstdio>\n'+s
s=s.replace('static unsigned orderAllocations=0;', 'static std::atomic<unsigned> orderAllocations{0};')
s+='''
int main() {
    size_t n=4600;
    std::vector<NativeAdrenoPhysicalSpan> layout(n);
    for(size_t i=0;i<n;++i)layout[i]={4096*i,0x100000+3*i*4096,4096,0x100000000+3*i*4096};
    std::vector<NativeAdrenoPhysicalSpan> overlap=layout;overlap.back().physical=layout[0].physical;overlap.back().aperture=layout[0].aperture;
    std::atomic<unsigned> initial{0};
    std::vector<std::thread> threads;
    for(unsigned t=0;t<8;++t)threads.emplace_back([&,t]{
        NativeAdrenoTaskPages local{};
        local.spans=(t%2?overlap:layout).data();local.span_count=n;local.bytes=4096*n;
        preparePlan(local,n);assert(local.prepared_cache && !local.parallel_cache);
        ++initial;
        while(!patched::NativeAdrenoParallelCacheWorkerReady())std::this_thread::yield();
        assert(patched::parallelCacheLock);
        // An already prepared mapping must remain serial even after publication.
        assert(!local.parallel_cache);
        for(unsigned i=0;i<24;++i){
            preparePlan(local,n);
            assert(local.prepared_cache && local.parallel_cache==(t%2==0));
        }
    });
    while(initial.load()!=8)std::this_thread::yield();
    assert(patched::NativeAdrenoStartParallelCacheWorker());
    for(auto &thread:threads)thread.join();
    assert(orderAllocations==8*24);
    delete patched::parallelCacheCall;delete patched::parallelCacheLock;
    std::puts("PASS 8 concurrent preparers, atomic worker publication, unchanged pre-publish serial plans, 192 post-publication disjoint / overlapping cases");
}
'''
f=p/'tests/publish.cpp';f.write_text(s)
dest=p/'build/publish'
subprocess.run(['clang++','-arch','arm64','-std=c++17','-O2','-fsanitize=thread',str(f),'-o',str(dest)],check=True)
subprocess.run([str(dest)],check=True)
