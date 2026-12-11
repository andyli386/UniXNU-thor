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
static inline void
drawThorNativeRow(const uint32_t *row, uint32_t *panel)
{
	const ThorNeonU32x4 opaque = vdupq_n_u32(0xff000000u);
	for (uint32_t x = 0; x < 1440; x += 16) {
		const auto a = vld1q_u32(row + x);
		const auto b = vld1q_u32(row + x + 4);
		const auto c = vld1q_u32(row + x + 8);
		const auto d = vld1q_u32(row + x + 12);
		vst1q_u32(panel + x, vorrq_u32(a, opaque));
		vst1q_u32(panel + x + 4, vorrq_u32(b, opaque));
		vst1q_u32(panel + x + 8, vorrq_u32(c, opaque));
		vst1q_u32(panel + x + 12, vorrq_u32(d, opaque));
	}
}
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
  if ((first%128)==0) std::this_thread::yield();
  for(int y=first;y<last;y++) {
   assert(hits[y].fetch_add(1)==0);
   if (j->heavy)drawThorNativeRow(j->src+y*j->pitch,j->dst+y*1440);
  }
  assert(reader);active--;
 }
 void show(RowJob&job,int visibleY0,int visibleY1) {
  for(auto& h:hits)h=0;IOLockLock(fHelperLock);reader=true;
  	fHelperJob = &job;
	fHelperNextRow = visibleY0;
	fHelperEndRow = visibleY1;
	++fHelperGeneration;
	IOLockWakeup(fHelperLock, &fHelperGeneration, false);
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::ParallelRows);
#endif
	drawClaimedRows(&job, fBlendRow);
	/* No new helper can join once all ranges have been claimed.
	 * Existing helpers keep the job and its IOSurface reader live. */
	fHelperJob = nullptr;
#if XNU_PONG_ADRENO_PLATFORM
	if (fHelpersBusy != 0) {
		thorPresentStage(ThorPresentPhase::JoinHelpers);
	}
#endif
	while (fHelpersBusy != 0) {
		IOLockSleep(fHelperLock, &fHelpersBusy, THREAD_UNINT);
	}
	IOLockUnlock(fHelperLock);
  assert(active==0);reader=false;
  for(int y=0;y<3200;y++)assert(hits[y]==(visibleY0<=y && y<visibleY1));
 }
};
static constexpr int32_t kHelperRowGrain = 256;
#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)
static constexpr int32_t kThorNativeRowGrain = 64;
#endif

/* Enter and return with fHelperLock held. Each range is reserved once;
 * render outside the lock using this thread's own optional blend row. */
void
IOMobileFramebuffer::drawClaimedRows(const RowJob * job, uint32_t * blendRow)
{
#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)
	/* The native row job covers exactly 3200 rows. Admission and completion
	 * still use fHelperLock, so the presenter owns the job and reader until
	 * every participating helper has finished. Only the row cursor is shared
	 * inside the copy loop. Independent claims need no ordering. */
	if (job->thorNativeCopy) {
		const int32_t end = fHelperEndRow;
		IOLockUnlock(fHelperLock);
		for (;;) {
			const int32_t first = __atomic_fetch_add(&fHelperNextRow, kThorNativeRowGrain, __ATOMIC_RELAXED);
			if (first >= end) break;
			const int32_t remaining = end - first;
			drawRows(job, first, first + (remaining < kThorNativeRowGrain ? remaining : kThorNativeRowGrain), blendRow);
		}
		IOLockLock(fHelperLock);
		return;
	}
#endif
	while (fHelperNextRow < fHelperEndRow) {
		const int32_t first = fHelperNextRow;
		const int32_t remaining = fHelperEndRow - first;
		const int32_t last = first + (remaining < kHelperRowGrain ? remaining : kHelperRowGrain);
		fHelperNextRow = last;
		IOLockUnlock(fHelperLock);
		drawRows(job, first, last, blendRow);
		IOLockLock(fHelperLock);
	}
}

void
IOMobileFramebuffer::helperMain(void * self, wait_result_t result __unused)
{
	auto *fb = static_cast<IOMobileFramebuffer *>(self);
	uint64_t done = 0;

	IOLockLock(fb->fHelperLock);
	const unsigned index = fb->fHelpersStarted++;
	for (;;) {
		while (fb->fHelperGeneration == done) {
			IOLockSleep(fb->fHelperLock, &fb->fHelperGeneration, THREAD_UNINT);
		}
		done = fb->fHelperGeneration;
		/* A helper that wakes after the presenter drained the work
		 * must not retain or touch the stack-backed job. */
		if (!fb->fHelperJob || __atomic_load_n(&fb->fHelperNextRow, __ATOMIC_RELAXED) >= fb->fHelperEndRow) continue;
		++fb->fHelpersBusy;
#if XNU_PONG_ADRENO_PLATFORM
		__atomic_fetch_or(&gThorPresentHelperMask, 1u << index, __ATOMIC_RELAXED);
#endif
		fb->drawClaimedRows(fb->fHelperJob, fb->fHelperBlend[index]);
#if XNU_PONG_ADRENO_PLATFORM
		__atomic_fetch_and(&gThorPresentHelperMask, ~(1u << index), __ATOMIC_RELAXED);
#endif
		if (--fb->fHelpersBusy == 0) {
			IOLockWakeup(fb->fHelperLock, &fb->fHelpersBusy, true);
		}
	}
}


int main(){
 std::vector<uint32_t> src(1472*3200+32),dst(1440*3200+32),ref(dst);
 std::mt19937 rng(112);for(auto& x:src)x=rng();
 for(unsigned n:{1u,3u,7u}){IOMobileFramebuffer fb;std::vector<std::thread> helpers;
  for(unsigned i=0;i<n;i++)helpers.emplace_back([&]{try{fb.helperMain(&fb,0);}catch(Stopped&){}});
  for(;;){std::unique_lock lock(fb.backing.m);if(fb.fHelpersStarted==n)break;lock.unlock();std::this_thread::yield();}
  for(int k=0;k<1200;k++){bool native=k%2==0;int first=native?0:rng()%3190,last=native?3200:first+1+rng()%(3200-first);
   int pitch=k%4==0?1472:1440;bool heavy=k<8 || k%151==0;
   RowJob job{native,heavy,pitch,src.data()+16,dst.data()+16};
   if(heavy){std::fill(dst.begin(),dst.end(),0xdeadbeef);ref=dst;
    for(int y=first;y<last;y++)for(int x=0;x<1440;x++)ref[16+y*1440+x]=job.src[y*pitch+x]|0xff000000;
   }
   fb.show(job,first,last);if(heavy)assert(ref==dst);
  }
  {std::lock_guard g(fb.backing.m);fb.backing.stop=true;fb.backing.cv.notify_all();}
  for(auto& h:helpers)h.join();
 }
 puts("3600 mixed native/generic jobs, 2/4/8 participants, row ownership and stack reader lifetime, padded/packed output and guards OK");
}
