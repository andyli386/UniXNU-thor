from pathlib import Path
import subprocess
out=Path(__file__).resolve().parent
src=out.parent/'device/drivers/PongPower'
for name in ('ThorPas4Session.h','QcomScm.h'):
    (out/name).write_bytes((src/name).read_bytes())
text=(src/'ThorPas4Kernel.inc').read_text()
actual=text[text.index('static bool pasWait(uint32_t queue)'):text.index('\nstatic bool pasCommand',text.index('static bool pasWait(uint32_t queue)'))]
harness=r'''
#include "ThorPas4Session.h"
#include <cassert>
#include <cstdarg>
#include <cstdio>
using namespace ThorPas4;
using IOLock=int;
IOLock lockValue, *pasEvents=&lockValue;
WakeQueues pasQueues;
bool pasQueueError=false, locked=false;
unsigned sleeps=0, logCount=0, mode=0;
constexpr unsigned NSEC_PER_SEC=1000000000, THREAD_UNINT=0, THREAD_TIMED_OUT=1, THREAD_AWAKENED=0;
void clock_interval_to_deadline(unsigned seconds,unsigned unit,uint64_t *deadline) {
    assert(seconds==2 && unit==NSEC_PER_SEC); *deadline=12345;
}
void IOLockLock(IOLock *) { assert(!locked); locked=true; }
void IOLockUnlock(IOLock *) { assert(locked); locked=false; }
unsigned IOLockSleepDeadline(IOLock *,void *,uint64_t deadline,unsigned flags) {
    assert(locked && deadline==12345 && flags==THREAD_UNINT);
    ++sleeps;
    assert(sleeps<=3 && "must be bounded by one absolute deadline");
    if(mode==1) {assert(pasQueues.signal(sleeps==1?43:42,1)); return THREAD_AWAKENED;}
    return THREAD_TIMED_OUT;
}
void IOLog(const char *,...) { assert(!locked); ++logCount; if(mode==2) assert(pasQueues.signal(42,1)); }
'''+actual+r'''
void reset(unsigned wanted=0) {pasQueues={};pasQueueError=false;sleeps=logCount=0;mode=wanted;assert(!locked);}
int main() {
    reset(); assert(!pasWait(42)); assert(pasQueueError && sleeps==1 && logCount==1 && !locked);
    reset(1); assert(pasWait(42)); assert(!pasQueueError && sleeps==2 && !logCount && pasQueues.take(43) && !pasQueues.take(42));
    reset(); assert(pasQueues.signal(42,1)); assert(pasWait(42)); assert(!sleeps && !logCount && !locked);
    reset(2); assert(!pasWait(42)); assert(pasQueueError && sleeps==1 && logCount==1 && pasQueues.take(42));
    reset(); unsigned invokes=0;
    Args init{0x42000201,0x82,4,0xfed14000,0};
    auto r=transact(init,[&](Args a)->Result{++invokes;assert(a.function==init.function);return {QCOM_SCM_WAITQ_SLEEP,42,77,0,0};},pasWait,
        [](uint32_t,uint32_t){assert(false);return false;},[]{assert(false);});
    assert(r.status==-2004 && invokes==1 && sleeps==1 && r.token==77);
    puts("PASS actual PAS4 wait: lost wake bounded, spurious/early wake, late token retained, -2004 without resume");
}
'''
(out/'actual-pas4-wait.cpp').write_text(harness)
for sanitizer in (False,True):
    target=out/('actual-pas4-wait-sanitized' if sanitizer else 'actual-pas4-wait')
    flags=['-fsanitize=address,undefined','-fno-omit-frame-pointer'] if sanitizer else []
    subprocess.run(['xcrun','clang++','-std=c++17','-O1','-g',*flags,str(out/'actual-pas4-wait.cpp'),'-o',str(target)],check=True)
    subprocess.run([str(target)],check=True)
