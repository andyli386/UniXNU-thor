#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <random>
#include <thread>
#include <unordered_map>
using IOReturn=int;
constexpr int kIOReturnSuccess=0,kIOReturnBusy=-20,kIOReturnTimeout=-11;
constexpr int kMillisecondScale=1,THREAD_ABORTSAFE=1,THREAD_AWAKENED=2;
constexpr unsigned SWAP_QUEUE=2;
struct IOLock{std::mutex gate;std::condition_variable cv;bool timeoutOnWake=false;};
static void IOLockLock(IOLock*p){p->gate.lock();}
static void IOLockUnlock(IOLock*p){p->gate.unlock();}
static void clock_interval_to_deadline(uint32_t ms,int,uint64_t *out){*out=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count()+ms;}
static int IOLockSleepDeadline(IOLock*p,void*,uint64_t until,int){
 std::unique_lock<std::mutex> lock(p->gate,std::adopt_lock);
 auto r=p->cv.wait_until(lock,std::chrono::steady_clock::time_point(std::chrono::milliseconds(until)));
 lock.release();
 return r==std::cv_status::timeout || p->timeoutOnWake ? -1:THREAD_AWAKENED;
}
#define swapWord(s,unused) (*(s))
class IOMobileFramebuffer {
public:
 IOLock lock;
 IOLock* fSwapLock=&lock;
 uint64_t fSwapSequence=0;
 unsigned fSwapFirst=0,fSwapsWaiting=0;
struct {uint64_t ticket; IOReturn result;} fRetired[64];
	uint64_t fSwapTicket[SWAP_QUEUE];       /* generation observed when each swap was enqueued */
	bool fSwapArchive[SWAP_QUEUE];          /* only locally issued IDs extend the history */
	uint32_t fZeroSequence;                 /* pending entry identity when SwapEnd supplied zero */
	/* Store only adjacent, individually observed retirements with the same result.
	 * Lookup is newest first, so a second retirement of one ID supersedes the first. */
	struct RetiredRun { uint32_t first, last; IOReturn result; };
	static constexpr unsigned kRetiredRuns = 16;
	RetiredRun fRetiredRuns[kRetiredRuns];
	unsigned fNewestRun, fRunCount;
	uint32_t beginSwap();
	void recordRetired(uint64_t ticket, IOReturn result, bool archive);
	bool lookupRetired(uint64_t ticket, IOReturn &result, bool &history) const;
	
 IOReturn waitSwap(uint32_t,uint32_t,uint64_t);
 std::unordered_map<uint64_t,bool> queueEligibility;
 uint64_t submit(uint32_t id,unsigned slot=0){
  std::lock_guard<std::mutex> lk(lock.gate);
  const uint32_t *swap=&id;
  const uint32_t wireID = swapWord(swap, SWAP_ID);
	fSwapArchive[slot] = wireID && wireID <= fSwapSequence && fSwapSequence <= UINT32_MAX;
	if (wireID) {
		fSwapTicket[slot] = (fSwapSequence & ~uint64_t(UINT32_MAX)) | wireID;
	} else {
		/* SwapEnd accepts raw caller-supplied IDs. For zero the wait ABI
		 * selects this queue entry, even if other zero-ID swaps were retired. */
		if (++fZeroSequence == 0) ++fZeroSequence;
		fSwapTicket[slot] = uint64_t(fZeroSequence) << 32;
	}

  queueEligibility[fSwapTicket[slot]]=fSwapArchive[slot];return fSwapTicket[slot];
 }
 void finish(uint64_t t,IOReturn result){
  std::lock_guard<std::mutex> lk(lock.gate);
  recordRetired(t,result,queueEligibility[t]);lock.cv.notify_all();
 }
 bool check(uint64_t t,IOReturn &v,bool &h){std::lock_guard<std::mutex>lk(lock.gate);return lookupRetired(t,v,h);}
};
uint32_t IOMobileFramebuffer::beginSwap()
{
    IOLockLock(fSwapLock);
    if (uint32_t(++fSwapSequence) == 0) {
        ++fSwapSequence;
        fRunCount = 0;
    }
    const uint32_t id = uint32_t(fSwapSequence);
    IOLockUnlock(fSwapLock);
    return id;
}

/* Caller holds fSwapLock. Preserve the direct lookup for all retirements, including
 * errors. Only extend history for IDs actually issued before the first wire wrap;
 * across reuse the caller cannot express a generation in a new explicit query. */
void IOMobileFramebuffer::recordRetired(uint64_t ticket, IOReturn result, bool archive)
{
    if (!ticket) return;
    const uint32_t id = uint32_t(ticket);
    fRetired[id % 64] = {ticket, result};
    if (!archive || fSwapSequence > UINT32_MAX) return;

    if (fRunCount) {
        RetiredRun &last = fRetiredRuns[fNewestRun];
        if (last.result == result && last.last != UINT32_MAX && last.last + 1 == id) {
            last.last = id;
            return;
        }
        fNewestRun = (fNewestRun + 1) % kRetiredRuns;
    }
    if (fRunCount < kRetiredRuns) ++fRunCount;
    fRetiredRuns[fNewestRun] = {id, id, result};
}

bool IOMobileFramebuffer::lookupRetired(uint64_t ticket, IOReturn &result, bool &history) const
{
    if (!ticket) return false;
    const uint32_t id = uint32_t(ticket);
    const auto &slot = fRetired[id % 64];
    if (slot.ticket == ticket) {
        result = slot.result;
        return true;
    }
    if (fSwapSequence > UINT32_MAX || ticket > fSwapSequence) return false;
    for (unsigned i = 0; i < fRunCount; ++i) {
        const RetiredRun &run = fRetiredRuns[(fNewestRun + kRetiredRuns - i) % kRetiredRuns];
        if (run.first <= id && id <= run.last) {
            result = run.result;
            history = true;
            return true;
        }
    }
    return false;
}

/* 22H374 IOMFBDisplay::is_ready/update_power_state use ID zero before
 * the first SwapBegin. Zero means the queued work, not an invalid frame.
 * High-bit flags are readiness polls (can_update expects Busy); they must
 * never sleep for a future frame and stall the render server. */
IOReturn IOMobileFramebuffer::waitSwap(uint32_t id,uint32_t flags,uint64_t timeout)
{
#if XNU_PONG_ADRENO_PLATFORM
    const uint64_t began = mach_absolute_time();
    const uint32_t requested = id;
#endif
    uint64_t deadline;
    clock_interval_to_deadline((uint32_t)(timeout && timeout<1000?timeout:1000),kMillisecondScale,&deadline);
    IOReturn result = kIOReturnSuccess;
    IOLockLock(fSwapLock);
    bool history = false;
    uint64_t ticket = (fSwapSequence & ~uint64_t(UINT32_MAX)) | id;
    const bool hasTarget = id != 0 || fSwapsWaiting != 0;
    if (!id && hasTarget) {
        const unsigned last=(fSwapFirst+fSwapsWaiting-1)%SWAP_QUEUE;
        ticket=fSwapTicket[last];
        id=uint32_t(ticket);
    }
    if (hasTarget) {
        while (!lookupRetired(ticket, result, history)) {
            if (flags & 0x80000000u) {
                result = kIOReturnBusy;
                break;
            }
            /* The presenter can retire this ID before sleep reacquires fSwapLock. */
            if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_ABORTSAFE) != THREAD_AWAKENED &&
                !lookupRetired(ticket, result, history)) {
                result = kIOReturnTimeout;
                break;
            }
        }
    }
#if XNU_PONG_ADRENO_PLATFORM
    const uint32_t slotID = uint32_t(fRetired[id%64].ticket);
    const unsigned queued = fSwapsWaiting;
#endif
    IOLockUnlock(fSwapLock);
#if XNU_PONG_ADRENO_PLATFORM
    if (history) {
        static unsigned reports;
        if (__atomic_fetch_add(&reports, 1u, __ATOMIC_RELAXED) < 8)
            IOLog("THOR SWAP HISTORY: requested=%u id=%u slot_id=%u flags=%#x result=%#x\n",
                requested, id, slotID, flags, static_cast<unsigned>(result));
    }
    const uint64_t elapsed = micros(mach_absolute_time() - began);
    if (elapsed >= kSlowDisplayUs &&
        __atomic_fetch_add(&gSlowSwapWaitReceipts, 1, __ATOMIC_RELAXED) < kDisplayReceiptLimit) {
        IOLog("PONG SWAP WAIT: at_us=%llu elapsed_us=%llu requested=%u id=%u flags=%#x "
            "slot_id=%u queued=%u result=%#x\n", micros(began), elapsed, requested, id,
            flags, slotID, queued, static_cast<unsigned>(result));
    }
#endif
    return result;
}


constexpr uint32_t POLL=0x80000000u;
constexpr int OK=0,ERR=-8,OTHER=-12;
int main(){
 using F=IOMobileFramebuffer;
 F a{};
 assert(a.waitSwap(0,POLL,0)==OK);
 assert(a.waitSwap(1,POLL,0)==kIOReturnBusy);
 assert(a.waitSwap(1,0,3)==kIOReturnTimeout);
 assert(a.submit(5)==5);
 assert(a.waitSwap(5,POLL,0)==kIOReturnBusy);
 for(unsigned k=1;k<=2000;++k) {
  assert(a.beginSwap()==k);
  if(k==234)continue;
  a.finish(a.submit(k),k>=501 && k<=650 ? ERR : OK);
  if(k==64||k==65||k==128){assert(a.waitSwap(1,POLL,0)==OK);}
 }
 for(auto k:{1,499,500,651,1600,1999}) {assert(a.waitSwap(k,POLL,0)==OK);}
 assert(a.waitSwap(234,POLL,0)==kIOReturnBusy);
 assert(a.waitSwap(234,0,3)==kIOReturnTimeout);
 assert(a.waitSwap(2001,POLL,0)==kIOReturnBusy);
 for(auto k:{501,583,650})assert(a.waitSwap(k,POLL,0)==ERR);
 int rv=100;bool hist=false;
 assert(a.check(501,rv,hist) && hist && rv==ERR);
 a.finish(a.submit(234),OTHER);assert(a.waitSwap(234,POLL,0)==OTHER);
 a.finish(a.submit(501),OK); assert(a.waitSwap(501,POLL,0)==OK);
 // Reclaim its direct slot and verify newest retirement overrides an older error run.
 for(unsigned n=0;n<65;++n)a.finish(a.submit(a.beginSwap()),OK);
 a.finish(a.submit(565),OK);assert(a.waitSwap(501,POLL,0)==OK);
 assert(a.waitSwap(502,POLL,0)==ERR);
 F b{}; b.lock.timeoutOnWake=true;
 auto first=b.beginSwap(), second=b.beginSwap();
 std::thread cb2([&] {b.finish(b.submit(second,1),ERR);});
 cb2.join();assert(b.waitSwap(first,POLL,0)==kIOReturnBusy);assert(b.waitSwap(second,POLL,0)==ERR);
 std::thread cb1([&]{std::this_thread::sleep_for(std::chrono::milliseconds(10));b.finish(b.submit(first),OTHER);});
 assert(b.waitSwap(first,0,90)==OTHER);cb1.join();
 b.fSwapsWaiting=1;b.fSwapFirst=1;
 assert(b.waitSwap(0,POLL,0)==ERR);b.fSwapsWaiting=0;assert(b.waitSwap(0,POLL,0)==OK);
 F w{};w.beginSwap();uint64_t old=w.submit(1);w.finish(old,ERR);
 w.fSwapSequence=UINT32_MAX-2u;
 assert(w.beginSwap()==UINT32_MAX-1);
 auto pre=w.submit(UINT32_MAX-1);w.finish(pre,OTHER);
 assert(w.beginSwap()==UINT32_MAX);assert(w.beginSwap()==1);
 assert(w.waitSwap(1,POLL,0)==kIOReturnBusy);   // cannot match previous-generation direct slot
 assert(w.waitSwap(UINT32_MAX-1,POLL,0)==kIOReturnBusy);
 auto fresh=w.submit(1,1);
 w.finish(old,ERR);assert(w.waitSwap(1,POLL,0)==kIOReturnBusy);
 assert(w.submit(2)!=0);assert(w.waitSwap(2,POLL,0)==kIOReturnBusy);
 w.finish(fresh,OK);assert(w.waitSwap(1,POLL,0)==OK);
 for(unsigned j=2;j<=65;++j){assert(w.beginSwap()==j);w.finish(w.submit(j),ERR);}
 assert(w.waitSwap(1,POLL,0)==kIOReturnBusy);   // no inferred span after wire wrap
 assert(w.waitSwap(0,POLL,0)==OK);
 F ext{};
 for (int rc : {OK,ERR}) {
  unsigned id=rc==OK?42:43;
  auto tx=ext.submit(id);assert(ext.waitSwap(id,POLL,0)==kIOReturnBusy);
  ext.finish(tx,rc);assert(ext.waitSwap(id,POLL,0)==rc);
 }
 auto unallocated=ext.submit(45);
 for(unsigned j=1;j<=128;++j)ext.beginSwap();
 ext.finish(unallocated,ERR);
 assert(ext.waitSwap(45,POLL,0)==ERR);
 for(unsigned id=106;id<=109;++id)ext.finish(ext.submit(id),OK);
 assert(ext.waitSwap(42,POLL,0)==kIOReturnBusy);
 assert(ext.waitSwap(43,POLL,0)==kIOReturnBusy);
 assert(ext.waitSwap(45,POLL,0)==kIOReturnBusy);
 auto z1=ext.submit(0);ext.fSwapsWaiting=1;
 assert(ext.waitSwap(0,POLL,0)==kIOReturnBusy);
 ext.finish(z1,ERR);assert(ext.waitSwap(0,POLL,0)==ERR);
 auto z2=ext.submit(0);assert(z1!=z2);assert(ext.waitSwap(0,POLL,0)==kIOReturnBusy);
 ext.finish(z2,OK);assert(ext.waitSwap(0,POLL,0)==OK);
 ext.fSwapsWaiting=0;assert(ext.waitSwap(0,POLL,0)==OK);
 F fuzz{}; std::mt19937 rng(201202);std::unordered_map<unsigned,int> actual;
 unsigned top=0;
 for(unsigned i=0;i<20000;++i){
  if(top==0||rng()%4!=0){top=fuzz.beginSwap();}
  unsigned target=(rng()%3==0)? 1+rng()%top:top;
  if(rng()%6){int rc=(rng()%11)?OK:ERR;fuzz.finish(fuzz.submit(target),rc);actual[target]=rc;}
  unsigned q=1+rng()%(top+10);int rr;bool h=false;
  if(fuzz.check(q,rr,h)){assert(actual.count(q)&&actual[q]==rr);}
 }
 puts("PASS: exact 64/65/2000, unissued explicit success/failure direct only, duplicate zero IDs pending, holes, failures, retry overrides, interrupt recheck, two clients out-of-order, zero/default, wrap/reuse, 20000 randomized operations");
}
