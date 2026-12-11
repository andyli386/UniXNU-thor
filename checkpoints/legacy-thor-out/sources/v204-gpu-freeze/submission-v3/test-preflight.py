from pathlib import Path
import subprocess
import json
out = Path(__file__).resolve().parent
v2 = out.parent / 'queue-v2/candidate'
def fn(s,sig):
 i=s.index(sig)
 return s[i:s.index('\n}',i)+2]
before = r'''
#include <atomic>
#include <cassert>
#include <chrono>
#include <thread>
#include <mutex>
#include <vector>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#define NBLOG(...) do{}while(0)
using u64=uint64_t;
static u64 nowUs(){return 1;}
static struct { void add(u64){} } gTimeWaitScheduled,gTimeWaitCompleted;
static NSMutableSet *gInFlight;static pthread_mutex_t gResourceHandoffMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gResourceHandoffChanged=PTHREAD_COND_INITIALIZER;
static struct CommitRecord {uint32_t index;u64 committedUs,ageUs,scheduledUs;int work;}gCommitRing[32];
static std::mutex gCommitLock;
static std::atomic<unsigned> gCommits{0},gCommitFailures{0};
static int scenario; enum {OWNERSHIP,REGISTER,COMMIT_REFUSED,SUCCESS,EARLY};
static dispatch_semaphore_t stop,go,completedBegan,completedGo,enteredRuntime,lateCallbacks;
static dispatch_group_t nativeCompleted,nativeScheduled;
static thread_local bool inScheduled;
static std::atomic<unsigned> completedCalls{0},scheduledCalls{0},cleanups{0},nested{0},local{0};
static int nmb_command_buffer_wait(void*,u64){
 ++completedCalls;dispatch_semaphore_signal(enteredRuntime);
 if(inScheduled)return -1;
 dispatch_group_wait(nativeCompleted,DISPATCH_TIME_FOREVER);return 0;
}
static bool nmb_command_buffer_wait_scheduled(void*){
 ++scheduledCalls;dispatch_semaphore_signal(enteredRuntime);
 if(inScheduled)return false;
 dispatch_group_wait(nativeScheduled,DISPATCH_TIME_FOREVER);return true;
}
static bool producerTimingOn(){return false;}
static NSString *lastError(){return @"registration refused";}
using HostRanges=std::vector<int>;
namespace pongsurface{static bool begin(id,std::vector<int>&){
 dispatch_semaphore_signal(stop);dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);return scenario!=OWNERSHIP;
}}
static bool syncActiveImports(id,id,int,HostRanges&){return true;}
static void flushSurfaces(id,HostRanges&){}
template<typename... T>static void frameEvent(T...){}
static void scheduled(void*);static void completed(void*);
static void *ctx; static void(*sched)(void*),(*comp)(void*);
static bool nmb_command_buffer_on_completed(void*,void(*c)(void*),void*p){ctx=p;comp=c;return true;}
static bool nmb_command_buffer_on_scheduled(void*,void(*c)(void*),void*){sched=c;return scenario!=REGISTER;}
static void deliver(){
 inScheduled=true;sched(ctx);inScheduled=false;
 dispatch_group_leave(nativeScheduled);
 comp(ctx);dispatch_group_leave(nativeCompleted);
}
static bool nmb_command_buffer_commit(void*) {
 if(scenario==COMMIT_REFUSED)return false;
 if(scenario==EARLY)deliver();
 else dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
  dispatch_semaphore_wait(lateCallbacks,DISPATCH_TIME_FOREVER);deliver();
 });
 return true;
}
'''
decl = r'''
@interface NBQueue:NSObject
@property(atomic,strong) dispatch_queue_t completionQueue;
@end
@implementation NBQueue
@end
@interface NBCommandBuffer:NSObject{
@public
 bool _submissionDecided;
 unsigned _submissionWaiters;
 void *_handle;
 std::vector<int> displayHandoffs;
 int encodedWork;u64 createdUs,traceNumber,writerBeginUs,submitUs;
 BOOL _resourceHandoffFinished; unsigned _resourceHandoffWaiters;
}
@property(atomic) BOOL committed,failedLocally;
@property(nonatomic) BOOL schedulingDelivered;
@property u64 committedUs;
@property uint32_t commitIndex;
@property(atomic,strong) NSObject *serialHandlerMarker;
@property(nonatomic,strong) NBQueue *queue;
@property(nonatomic,strong) NSMutableArray *completedHandlers,*scheduledHandlers;
@property(nonatomic,strong) NSMutableSet *resourceOwners,*surfaces;
@property(nonatomic,strong) NSString *encodeFailure;
@property(nonatomic,strong) dispatch_group_t handlers,schedulingHandlers;
- (void)waitForResourceHandoff;
- (void)waitUntilCompleted;
- (void)waitUntilScheduled;
- (void)commit;
- (void)didSchedule;
- (void)finish;
@end
'''
implementation = r'''
@implementation NBCommandBuffer
- (instancetype)init {
 if((self=[super init])){
  _completedHandlers=[NSMutableArray array];_scheduledHandlers=[NSMutableArray array];
  _surfaces=[NSMutableSet set];_resourceOwners=[NSMutableSet set];_queue=[NBQueue new];
  _handlers=dispatch_group_create();_schedulingHandlers=dispatch_group_create();
 }return self;
}
- (void)refuse:(NSString *)why {self.encodeFailure=why;}
- (void)tracePhase:(unsigned)phase {(void)phase;}
'''
main = r'''
static bool got(dispatch_semaphore_t s,int ms){
 return !dispatch_semaphore_wait(s,dispatch_time(DISPATCH_TIME_NOW,ms*NSEC_PER_MSEC));
}
static bool done(dispatch_group_t s,int ms){
 return !dispatch_group_wait(s,dispatch_time(DISPATCH_TIME_NOW,ms*NSEC_PER_MSEC));
}
int main(int argc,char **argv){@autoreleasepool{
 assert(argc==3);bool patched=atoi(argv[1]);scenario=atoi(argv[2]);
 const bool rejected=scenario<=COMMIT_REFUSED;
 auto q=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
 stop=dispatch_semaphore_create(0);go=dispatch_semaphore_create(0);enteredRuntime=dispatch_semaphore_create(0);
 completedBegan=dispatch_semaphore_create(0);completedGo=dispatch_semaphore_create(0);lateCallbacks=dispatch_semaphore_create(0);
 nativeCompleted=dispatch_group_create();nativeScheduled=dispatch_group_create();
 dispatch_group_enter(nativeCompleted);dispatch_group_enter(nativeScheduled);
 gInFlight=[NSMutableSet set];auto b=[NBCommandBuffer new];
 auto wh=dispatch_group_create(),ws=dispatch_group_create(),commit=dispatch_group_create();
 // No group is armed for an uncommitted command buffer.
 [b waitUntilCompleted];[b waitUntilScheduled];assert(!completedCalls && !scheduledCalls);
 b.queue.completionQueue=dispatch_queue_create("test.completion",DISPATCH_QUEUE_SERIAL);
 if(scenario==EARLY)[b.scheduledHandlers addObject:[^(id cb){
  [cb waitUntilScheduled];[cb waitUntilCompleted];++nested;
 } copy]];
 [b.completedHandlers addObject:[^(id cb){
  [cb waitUntilCompleted];++local;
  dispatch_semaphore_signal(completedBegan);dispatch_semaphore_wait(completedGo,DISPATCH_TIME_FOREVER);
 } copy]];
 dispatch_group_async(commit,q,^{[b commit];});
 assert(got(stop,2000));assert(b.committed);
 for(int i=0;i<2;i++){
  dispatch_group_async(wh,q,^{[b waitUntilCompleted];});
  dispatch_group_async(ws,q,^{[b waitUntilScheduled];});
 }
 if(patched){
  for(unsigned i=0;i<2000;i++){
   pthread_mutex_lock(&gResourceHandoffMutex);unsigned n=b->_submissionWaiters;pthread_mutex_unlock(&gResourceHandoffMutex);
   if(n==4)break;assert(i<1999);std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  assert(!completedCalls && !scheduledCalls);
 }else {for(int i=0;i<4;i++)assert(got(enteredRuntime,2000));}
 assert(!done(wh,1) && !done(ws,1));
 dispatch_semaphore_signal(go);
 if(scenario==SUCCESS){
  assert(done(commit,2000));assert(!done(wh,1) && !done(ws,1));
  dispatch_semaphore_signal(lateCallbacks);
 }
 assert(got(completedBegan,2000));assert(local==1);assert(!done(wh,5));
 assert(done(ws,20)==(!rejected||patched));
 dispatch_semaphore_signal(completedGo);
 assert(done(wh,100)==(!rejected||patched));assert(done(commit,2000));
 assert(cleanups==1);assert(!rejected||b.failedLocally);
 if(patched&&rejected)assert(!completedCalls&&!scheduledCalls);
 assert(nested==(scenario==EARLY));
 std::_Exit(0);
}}
'''
counts={}
for name,p in [('queue-v2',v2/'NativeBridgeMetalFrontend.mm'),('submission-v3',out/'NativeBridgeMetalFrontend.mm')]:
    s=p.read_text();patched=name=='submission-v3'
    marker=s[s.index('struct NBDeliveringCompletion {'):s.index('::current=nullptr;')+len('::current=nullptr;')]
    helper=fn(s,'static NSObject *serialCompletionMarker(dispatch_queue_t queue) {')
    code=before+marker+'\n'+decl+helper+'\n'+implementation
    if patched:
        code+=fn(s,'- (void)publishSubmissionDecision {')+'\n'+fn(s,'- (void)waitForSubmissionDecision {')+'\n'
    for sig in ['- (void)waitForResourceHandoff {','- (void)commit {','- (void)didSchedule {','- (void)waitUntilCompleted {','- (void)waitUntilScheduled {']:
        code+=fn(s,sig)+'\n'
    finish=s[s.index(' @synchronized(gInFlight){[gInFlight removeObject:self];}'):s.index(' // Transport only')]
    code+='- (void)finish {++cleanups;\n'+finish+'\n}\n@end\n'
    # Retain the production trampoline through the point where it can publish
    # submission; omit only the GPU timing bookkeeping around finish.
    start=s.index('static void scheduled(void *context) {')
    end=s.index(' const uint64_t callbackBegan=nowUs();',start)
    callbacks=s[start:end].replace(' gCompleted++;','')
    code+=callbacks+' [commandBuffer finish];\n}\n'+main
    cpp=out/(name+'.mm');exe=out/(name+'.test');cpp.write_text(code)
    subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fobjc-arc','-fblocks','-Wall','-Werror','-Wno-unused-parameter','-Wno-unused-private-field','-fsanitize=address,undefined','-framework','Foundation','-framework','Metal',cpp,'-o',exe],check=True)
    cases={}
    for i,case in enumerate(('ownership-refused','scheduled-registration-refused','runtime-commit-refused','delayed-GPU','callbacks-before-commit-return')):
        for repeat in range(12):subprocess.run([exe,str(int(patched)),str(i)],timeout=5,check=True)
        cases[case]=12
        print(name,case,12,flush=True)
    counts[name]=cases
(out/'preflight-results.json').write_text(json.dumps(counts,indent=2)+'\n')
