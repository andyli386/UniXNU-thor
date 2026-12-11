#include <arm_neon.h>
#include <atomic>
#include <algorithm>
#include <cassert>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>
#include <random>
#define XNU_PONG_ADRENO_PLATFORM 1
using ThorNeonU32x4=uint32x4_t;
NATIVE_ROW
struct L {std::mutex m;std::condition_variable cv;bool stop=false;};
struct Stopped {};
void IOLockLock(L*l){l->m.lock();}
void IOLockUnlock(L*l){l->m.unlock();}
void IOLockSleep(L*l,void*,int){std::unique_lock<std::mutex> g(l->m,std::adopt_lock);l->cv.wait(g);if(l->stop)throw Stopped{};g.release();}
void IOLockWakeup(L*l,void*,bool){l->cv.notify_all();}
constexpr int THREAD_UNINT=0;
using wait_result_t=int;
unsigned gThorPresentHelperMask;
enum class ThorPresentPhase {ParallelRows,JoinHelpers};
void thorPresentStage(ThorPresentPhase){}
struct RowJob {bool thorNativeCopy;bool heavy;int pitch;uint32_t* src,*dst;};
struct IOMobileFramebuffer {
 L backing,*fHelperLock=&backing;
 int32_t fHelperNextRow=0,fHelperEndRow=0;
 const RowJob *fHelperJob=nullptr;
 uint64_t fHelperGeneration=0;
 unsigned fHelpersBusy=0,fHelpersStarted=0;
 uint32_t* fHelperBlend[7]={},*fBlendRow=nullptr;
 std::atomic_int hits[3200],active{0};std::atomic_bool reader{false};
 void drawClaimedRows(const RowJob *,uint32_t *);
 static void helperMain(void*,wait_result_t);
 void drawRows(const RowJob*j,int32_t first,int32_t last,uint32_t*){
  assert(reader && first>=0 && last<=3200 && first<last);active++;
  if ((first%13)==7) std::this_thread::yield();
  for(int y=first;y<last;y++) {
   assert(hits[y].fetch_add(1)==0);
   if (j->heavy)drawThorNativeRow(j->src+y*j->pitch,j->dst+y*1440);
  }
  assert(reader);active--;
 }
 void show(RowJob&job,int visibleY0,int visibleY1) {
  for(auto& h:hits)h=0;IOLockLock(fHelperLock);reader=true;
  CLOSE_JOB
  assert(active==0);reader=false;
  for(int y=0;y<3200;y++)assert(hits[y]==(visibleY0<=y && y<visibleY1));
 }
};
METHODS
int main(){
 std::vector<uint32_t> src(1472*3200+32),dst(1440*3200+32),ref(dst);
 std::mt19937 rng(112);for(auto& x:src)x=rng();
 for(unsigned n:{1u,3u,7u}){IOMobileFramebuffer fb;std::vector<std::thread> helpers;
  for(unsigned i=0;i<n;i++)helpers.emplace_back([&]{try{fb.helperMain(&fb,0);}catch(Stopped&){}});
  for(;;){std::unique_lock lock(fb.backing.m);if(fb.fHelpersStarted==n)break;lock.unlock();std::this_thread::yield();}
  for(int k=0;k<800;k++){bool native=k%2==0;int first=native?0:rng()%3190,last=native?3200:first+1+rng()%(3200-first);
   int pitch=k%4==0?1472:1440;bool heavy=k<8;
   RowJob job{native,heavy,pitch,src.data()+16,dst.data()+16};
   if(heavy){std::fill(dst.begin(),dst.end(),0xdeadbeef);ref=dst;
    for(int y=first;y<last;y++)for(int x=0;x<1440;x++)ref[16+y*1440+x]=job.src[y*pitch+x]|0xff000000;
   }
   fb.show(job,first,last);if(heavy)assert(ref==dst);
  }
  {std::lock_guard g(fb.backing.m);fb.backing.stop=true;fb.backing.cv.notify_all();}
  for(auto& h:helpers)h.join();
 }
 puts("2400 mixed native/generic jobs, 2/4/8 participants, row ownership and stack reader lifetime, padded/packed output and guards OK");
}
