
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
struct NBDeliveringCompletion {
 const void *command;
 NBDeliveringCompletion *previous;
 static thread_local NBDeliveringCompletion *current;
 explicit NBDeliveringCompletion(const void *object):command(object),previous(current){current=this;}
 ~NBDeliveringCompletion(){current=previous;}
 static bool contains(const void *object){
  for(auto p=current;p;p=p->previous)if(p->command==object)return true;
  return false;
 }
};
thread_local NBDeliveringCompletion *NBDeliveringCompletion::current=nullptr;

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
static NSObject *serialCompletionMarker(dispatch_queue_t queue) {
 if(!queue || ![queue conformsToProtocol:@protocol(OS_dispatch_queue_serial)])return nil;
 static char association;
 NSObject *marker=objc_getAssociatedObject(queue,&association);
 if(marker)return marker;
 @synchronized([NBQueue class]){
  marker=objc_getAssociatedObject(queue,&association);
  if(!marker){
   marker=[NSObject new];
   void *key=(__bridge void *)marker;
   dispatch_queue_set_specific(queue,key,key,nullptr);
   objc_setAssociatedObject(queue,&association,marker,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
  }
 }
 return marker;
}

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
- (void)publishSubmissionDecision {
 if(__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))return;
 pthread_mutex_lock(&gResourceHandoffMutex);
 __atomic_store_n(&_submissionDecided,true,__ATOMIC_RELEASE);
 if(_submissionWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)waitForSubmissionDecision {
 if(__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))return;
 pthread_mutex_lock(&gResourceHandoffMutex);
 ++_submissionWaiters;
 while(!__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))
  pthread_cond_wait(&gResourceHandoffChanged,&gResourceHandoffMutex);
 --_submissionWaiters;
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)waitForResourceHandoff {
 pthread_mutex_lock(&gResourceHandoffMutex);
 ++_resourceHandoffWaiters;
 while(!_resourceHandoffFinished)
  pthread_cond_wait(&gResourceHandoffChanged,&gResourceHandoffMutex);
 --_resourceHandoffWaiters;
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)commit {
 @synchronized(self){
  if(self.committed){NBLOG(@"native-metal: commit twice");return;}
  dispatch_group_enter(_handlers);
  dispatch_group_enter(_schedulingHandlers);
  self.committedUs=nowUs();
  self.committed=YES;
 }
 [self tracePhase:1];
 {
  std::lock_guard<std::mutex> lock(gCommitLock);
  // Assign once under the same lock as publication. A concurrent commit cannot reuse this index.
  const uint32_t index=(uint32_t)(gCommits.fetch_add(1)+1);self.commitIndex=index;
  CommitRecord &r=gCommitRing[index%32];
  r={};r.index=index;r.committedUs=self.committedUs;r.ageUs=self.committedUs-createdUs;r.work=encodedWork;
 }
 @synchronized(gInFlight){[gInFlight addObject:self];}
 if(!self.encodeFailure) {
  if(producerTimingOn() && _surfaces.count)writerBeginUs=nowUs();
  if(!pongsurface::begin(_surfaces,displayHandoffs))
   [self refuse:@"IOSurface CPU/GPU ownership handoff unavailable"];
 }
 const uint64_t syncBegan=nowUs();
 HostRanges kernelSynced;
 if(!self.encodeFailure && !syncActiveImports(_surfaces,_resourceOwners,2,kernelSynced))
  [self refuse:@"explicit imported-page publication failed"];
 if(!self.encodeFailure) {
  const uint64_t flushBegan=nowUs();flushSurfaces(_surfaces,kernelSynced);
  frameEvent(61,traceNumber,2,flushBegan-syncBegan,nowUs()-flushBegan,_surfaces.count,_resourceOwners.count,kernelSynced.size());
  // Completion owns this reference; the runtime orders the non-owning scheduled callback before it.
  void *context=(__bridge_retained void *)self;
  if(nmb_command_buffer_on_completed(_handle,completed,context) &&
     nmb_command_buffer_on_scheduled(_handle,scheduled,context)) {
   if(writerBeginUs && !displayHandoffs.empty())submitUs=nowUs();
   if(nmb_command_buffer_commit(_handle)){
    [self publishSubmissionDecision];
    return;
   }
  }
  (void)CFBridgingRelease(context);   // refused registration/commit cannot call the registered handlers
  [self refuse:[@"commit: " stringByAppendingString:lastError()]];
 }
 self.failedLocally=YES;
 [self publishSubmissionDecision];
 gCommitFailures++;
 // This thread waits for real GPU completion and delivers Metal handlers.
 // Match the runtime's iOS user-interactive completion policy; cache cleanup
 // remains on its separate utility queue.
 dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE,0),^{[self finish];});
}
- (void)didSchedule {
 // The runtime can deliver scheduling before its commit call returns.
 [self publishSubmissionDecision];
 [self tracePhase:2];
 {
  const uint64_t took=nowUs()-self.committedUs;
  std::lock_guard<std::mutex> lock(gCommitLock);
  CommitRecord &r=gCommitRing[self.commitIndex%32];
  if(r.index==self.commitIndex)r.scheduledUs=took;
 }
 NSArray *handlers;
 @synchronized(self){
  _schedulingDelivered=YES;handlers=[_scheduledHandlers copy];[_scheduledHandlers removeAllObjects];
 }
 void (^run)(void)=^{
  for(MTLCommandBufferHandler block in handlers)block((id<MTLCommandBuffer>)self);
  dispatch_group_leave(self->_schedulingHandlers);
 };
 // Run on the runtime's scheduled-handler thread, preserving its ordering and own-wait
 // deadlock checks. The queue's completionQueue routes completed handlers only.
 run();
}
- (void)waitUntilCompleted {
 if(!self.committed)return;
 const uint64_t began=nowUs();
 // Our own GCD-dispatched handler is part of _handlers. The runtime may
 // already be done, but the group cannot finish until this call returns.
 if(NBDeliveringCompletion::contains((__bridge const void *)self)){
  NBLOG(@"native-metal: waitUntilCompleted refused inside its own completed handler");
  return;
 }
 // A runtime refusal (own handler, dependency cycle, thread cap or process
 // exit) means this thread cannot make the requested wait safely. Waiting
 // again on the frontend group would reintroduce the rejected deadlock.
 [self waitForSubmissionDecision];
 if(!self.failedLocally && nmb_command_buffer_wait(_handle,0)!=0){
  NBLOG(@"native-metal: waitUntilCompleted refused: %@",lastError());
  return;
 }
 // Locally refused commands have no runtime completion gate. Wait until
 // host cleanup and handler destination publication have both taken place.
 if(self.failedLocally)[self waitForResourceHandoff];
 NSObject *marker=self.serialHandlerMarker;
 const void *key=(__bridge const void *)marker;
 if(key && dispatch_get_specific(key)==key &&
    dispatch_group_wait(_handlers,DISPATCH_TIME_NOW)!=0){
  NBLOG(@"native-metal: waitUntilCompleted refused on its serial completion queue");
  return;
 }
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);
 gTimeWaitCompleted.add(began);
}
- (void)waitUntilScheduled {
 if(!self.committed)return;
 const uint64_t began=nowUs();
 [self waitForSubmissionDecision];
 if(!self.failedLocally && !nmb_command_buffer_wait_scheduled(_handle)){
  NBLOG(@"native-metal: waitUntilScheduled refused: %@",lastError());return;
 }
 dispatch_group_wait(_schedulingHandlers,DISPATCH_TIME_FOREVER);
 gTimeWaitScheduled.add(began);
}
- (void)finish {++cleanups;
 @synchronized(gInFlight){[gInFlight removeObject:self];}
 // All terminal paths have processed host cache acquire, IOSurface writer
 // release, and resource retention cleanup before publishing this predicate.
 NSArray *completedHandlers;
 @synchronized(self){
  // A frontend refusal or a failed submission never scheduled. Unblock its waiter without inventing a scheduled event.
  if(!_schedulingDelivered){_schedulingDelivered=YES;[_scheduledHandlers removeAllObjects];dispatch_group_leave(_schedulingHandlers);}
  completedHandlers=[_completedHandlers copy];[_completedHandlers removeAllObjects];
 }
 // Capture the actual destination together with its handlers. A queue's
 // completionQueue property may be reassigned after this publication.
 dispatch_queue_t queue=_queue.completionQueue;
 self.serialHandlerMarker=completedHandlers.count?serialCompletionMarker(queue):nil;
 pthread_mutex_lock(&gResourceHandoffMutex);
 _resourceHandoffFinished=YES;
 if(_resourceHandoffWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
 void (^run)(void)=^{
  NBDeliveringCompletion delivering((__bridge const void *)self);
  for(MTLCommandBufferHandler block in completedHandlers)block((id<MTLCommandBuffer>)self);
  dispatch_group_leave(self->_handlers);
 };
 // An empty handler list has no client work to dispatch. A waiter may
 // itself be running on the client's serial completion queue.
 if(queue && completedHandlers.count)dispatch_async(queue,run);else run();

}
@end
static void scheduled(void *context) {[(__bridge NBCommandBuffer *)context didSchedule];}
// The runtime's completion: the command buffer's own reference, taken at commit, is given back here.
static void completed(void *context) {

 NBCommandBuffer *commandBuffer=(__bridge_transfer NBCommandBuffer *)context;
 [commandBuffer publishSubmissionDecision];
 [commandBuffer finish];
}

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
 auto racing=dispatch_semaphore_create(0),admit=dispatch_semaphore_create(0); auto others=dispatch_group_create();
 for(int j=0;j<8;j++)dispatch_group_async(commit,q,^{dispatch_semaphore_signal(racing);dispatch_semaphore_wait(admit,DISPATCH_TIME_FOREVER);[b commit];});
 for(int j=0;j<8;j++)assert(got(racing,2000));
 for(int j=0;j<8;j++)dispatch_semaphore_signal(admit);
 assert(got(stop,2000));assert(b.committed);
 for(int j=0;j<8;j++)dispatch_group_async(others,q,^{[b commit];});
 assert(done(others,2000));assert(gCommits==1);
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
 assert(gCommits==1);assert(cleanups==1);assert(!rejected||b.failedLocally);
 if(patched&&rejected)assert(!completedCalls&&!scheduledCalls);
 assert(nested==(scenario==EARLY));
 std::_Exit(0);
}}
