from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
s=(p/'candidate/MiniIOSurface.cpp').read_text()
a=s.index('static MiniIOSurface *\nsurfaceCreate(');b=s.index('static void\nsurfaceHold(',a);create=s[a:b]
assert create.count('reservePackedReport(')==1
assert 'if (bpe == 0) {\n\t\tbpe = planeCount ? s->planes[0].bytesPerElement : defaultBytesPerElement(format, &inferredSlot);' in create
assert 'unsigned inferredSlot = kPackedFormatCount;' in create
claim=create.index('const bool reportInferred = reservePackedReport(')
assert create.rindex('return NULL;') < claim
assert create.rindex('IOLockLock(gSurfaceLock);',0,claim) < create.rindex('gSurfaceTable[sid] = s;',0,claim) < claim
post=create[claim:]
assert post.index('IOLockUnlock(gSurfaceLock);') < post.index('if (reportInferred)') < post.index('proc_selfname(') < post.index('IOLog(')
assert post.count('IOLog(')==1
code=(p/'build/test.mm').read_text().split('int main()')[0]+'''
#include <thread>
#include <mutex>
#include <array>
#include <atomic>
int main(){
 std::mutex surfaceLock;std::array<std::atomic<unsigned>,candidate::kPackedFormatCount> claimed{};
 std::thread threads[12];for(auto &thread:threads)thread=std::thread([&]{
   for(size_t t=0;t<100;t++)for(unsigned i=0;i<candidate::kPackedFormatCount;i++){
     const auto format=candidate::gPackedFormats[i].format;
     unsigned slot=candidate::kPackedFormatCount;candidate::defaultBytesPerElement(format,&slot);assert(slot==i);
     std::lock_guard<std::mutex> guard(surfaceLock);if(candidate::reservePackedReport(slot))claimed[slot]++;
   }
 });for(auto &thread:threads)thread.join();
 for(auto &counter:claimed)assert(counter==2);
 puts("12 concurrent creators, 15600 attempts, 26 receipts exactly. Source gates verified: successful publish, implicit non-planar geometry and release of surface lock before process lookup/log.");
}
'''
f=p/'build/receipt.mm';f.write_text(code);dst=p/'build/receipt'
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-Os',str(f),'-o',str(dst)],check=True)
subprocess.run([str(dst)],check=True)
