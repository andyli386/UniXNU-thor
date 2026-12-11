
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <atomic>
#include <mutex>
#include <cassert>
#include <cstdio>
#include <cstring>
#define NBLOG(...) do {} while(false)
static uint64_t nowUs(){return 1;}
static struct { void add(uint64_t){} } gTimeWaitCompleted;
static std::atomic<int> mode{0},waits{0};
static dispatch_semaphore_t entered;
extern "C" void *real_gate_new();
extern "C" int real_gate_wait(void *);
extern "C" void real_gate_end(void *);
extern "C" bool real_gate_awaited(void *);
extern "C" void real_gate_drop(void *);
static int nmb_command_buffer_wait(void *handle,uint64_t){
 ++waits;dispatch_semaphore_signal(entered);
 return handle?real_gate_wait(handle):mode.load();
}
static NSMutableSet *gInFlight;
static pthread_mutex_t gResourceHandoffMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gResourceHandoffChanged=PTHREAD_COND_INITIALIZER;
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

// dispatch_group_wait below can depend on a completed handler on another queue.
// The native completion gate is already open and cannot see these GCD waits.
// Each active waiter holds its handler stack alive until its group wait returns.
class NBHandlerWait {
 const NBDeliveringCompletion *owners=NBDeliveringCompletion::current;
 const void *target;
 NBHandlerWait *next=nullptr;
 bool linked=false;
 static std::mutex lock;
 static NBHandlerWait *first;
 bool owns(const void *command) const {
  for(auto *frame=owners;frame;frame=frame->previous)if(frame->command==command)return true;
  return false;
 }
public:
 explicit NBHandlerWait(const void *command):target(command){}
 NBHandlerWait(const NBHandlerWait&)=delete;
 NBHandlerWait& operator=(const NBHandlerWait&)=delete;
 bool begin() {
  if(!owners)return true;
  std::lock_guard<std::mutex> guard(lock);
  // A command delivers its completed handlers serially. While that thread is
  // in dispatch_group_wait, each active handler frame has one outgoing wait.
  for(const void *command=target;command;) {
   if(owns(command))return false;
   auto *wait=first;
   while(wait && !wait->owns(command))wait=wait->next;
   command=wait?wait->target:nullptr;
  }
  next=first;first=this;linked=true;
  return true;
 }
 ~NBHandlerWait() {
  if(!linked)return;
  std::lock_guard<std::mutex> guard(lock);
  auto **link=&first;
  while(*link!=this)link=&(*link)->next;
  *link=next;
 }
};
std::mutex NBHandlerWait::lock;
NBHandlerWait *NBHandlerWait::first=nullptr;

@interface NBQueue:NSObject
@property(atomic,strong) dispatch_queue_t completionQueue;
@end
@implementation NBQueue
@end
@interface NBCommandBuffer:NSObject {
@public bool _submissionDecided;unsigned _submissionWaiters;void *_handle; BOOL _resourceHandoffFinished; unsigned _resourceHandoffWaiters;
}
@property BOOL committed,failedLocally,schedulingDelivered;
@property(atomic,strong) NSObject *serialHandlerMarker;
@property(nonatomic,strong) NBQueue *queue;
@property(nonatomic,strong) NSMutableArray *completedHandlers,*scheduledHandlers;
@property(nonatomic,strong) dispatch_group_t handlers,schedulingHandlers;
- (void)waitForResourceHandoff;
- (void)waitForSubmissionDecision;
- (void)publishSubmissionDecision;
- (void)waitUntilCompleted;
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
- (instancetype)init {
 self=[super init];if(self){
  _committed=YES;_submissionDecided=true;_queue=[NBQueue new];_completedHandlers=[NSMutableArray array];_scheduledHandlers=[NSMutableArray array];_handlers=dispatch_group_create();_schedulingHandlers=dispatch_group_create();dispatch_group_enter(_handlers);dispatch_group_enter(_schedulingHandlers);
  @synchronized(gInFlight){[gInFlight addObject:self];}
 }return self;
}
- (void)finish {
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
- (void)waitForResourceHandoff {
 pthread_mutex_lock(&gResourceHandoffMutex);
 ++_resourceHandoffWaiters;
 while(!_resourceHandoffFinished)
  pthread_cond_wait(&gResourceHandoffChanged,&gResourceHandoffMutex);
 --_resourceHandoffWaiters;
 pthread_mutex_unlock(&gResourceHandoffMutex);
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
 // An inline handler keeps its native completion gate closed until it
 // returns. Record the dependency before waiting on either completion gate.
 NBHandlerWait wait((__bridge const void *)self);
 if(!wait.begin()){
  NBLOG(@"native-metal: waitUntilCompleted refused a completed-handler cycle");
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
@end
static bool signalWithin(dispatch_semaphore_t s,int ms){return !dispatch_semaphore_wait(s,dispatch_time(DISPATCH_TIME_NOW,ms*NSEC_PER_MSEC));}
static bool finished(dispatch_group_t g,int ms){return !dispatch_group_wait(g,dispatch_time(DISPATCH_TIME_NOW,ms*NSEC_PER_MSEC));}
int main(int argc,char **argv){@autoreleasepool{
 assert(argc==3);const bool patched=atoi(argv[1]);const char *scenario=argv[2];
 auto serial=dispatch_queue_create("com.apple.coreanimation.mtl_completion.regression",DISPATCH_QUEUE_SERIAL);
 auto global=dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE,0);
 auto done=dispatch_semaphore_create(0),handlerEnter=dispatch_semaphore_create(0),release=dispatch_semaphore_create(0);
 entered=dispatch_semaphore_create(0);gInFlight=[NSMutableSet set];
 NBCommandBuffer*b=[NBCommandBuffer new];b.queue.completionQueue=serial;
 if(!strncmp(scenario,"mixed-",6)){
  // The native transition holds its gate over the entire completion callback.
  // A has no destination, so finish calls its client inline. B dispatches the handler.
  const bool fixed=atoi(getenv("MIXED_FIXED"));
  const bool reverse=!strcmp(scenario,"mixed-dispatched-first");
  NBCommandBuffer *a=[NBCommandBuffer new];a.queue.completionQueue=nil;
  void *ga=real_gate_new(), *gb=real_gate_new();a->_handle=ga;b->_handle=gb;
  auto aEntered=dispatch_semaphore_create(0),bEntered=dispatch_semaphore_create(0);
  auto runA=dispatch_semaphore_create(0),runB=dispatch_semaphore_create(0);
  auto aRet=dispatch_semaphore_create(0),bRet=dispatch_semaphore_create(0);
  [a.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;
   dispatch_semaphore_signal(aEntered);dispatch_semaphore_wait(runA,DISPATCH_TIME_FOREVER);
   [b waitUntilCompleted];dispatch_semaphore_signal(aRet);
  } copy]];
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;
   dispatch_semaphore_signal(bEntered);dispatch_semaphore_wait(runB,DISPATCH_TIME_FOREVER);
   [a waitUntilCompleted];dispatch_semaphore_signal(bRet);
  } copy]];
  auto nativeA=dispatch_group_create();
  dispatch_group_async(nativeA,global,^{[a finish];real_gate_end(ga);});
  [b finish];real_gate_end(gb);
  assert(signalWithin(aEntered,2000)&&signalWithin(bEntered,2000));
  dispatch_semaphore_signal(reverse?runB:runA);
  assert(signalWithin(entered,1500));  // first waiter definitely reached the real native gate
  dispatch_semaphore_signal(reverse?runA:runB);
  if(fixed){
   assert(signalWithin(aRet,2000)&&signalWithin(bRet,2000));
   assert(finished(a.handlers,1000)&&finished(b.handlers,1000)&&finished(nativeA,1000));
   assert(a->_resourceHandoffFinished&&b->_resourceHandoffFinished);
   real_gate_drop(ga);real_gate_drop(gb);
  }else{
   assert(!signalWithin(aRet,250)&&!signalWithin(bRet,250));
   assert(!finished(a.handlers,0)&&!finished(b.handlers,0)&&real_gate_awaited(ga));
   assert(!finished(nativeA,0)); // its callback cannot open the gate until it returns
  }
 }else if(!strcmp(scenario,"rust-refusal")){
  mode=-1;
  dispatch_async(global,^{[b waitUntilCompleted];[b finish];dispatch_semaphore_signal(done);});
  assert(signalWithin(entered,1000));assert(signalWithin(done,patched?2000:80)==patched);
 }else if(!strcmp(scenario,"own")||!strcmp(scenario,"nested")){
  bool nested=!strcmp(scenario,"nested");
  NBCommandBuffer*c=[NBCommandBuffer new];
  if(nested) [c.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;[b waitUntilCompleted];} copy]];
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer> u){
   (void)u;dispatch_semaphore_signal(handlerEnter);if(nested)[c finish];else [(NBCommandBuffer *)(id)u waitUntilCompleted];dispatch_semaphore_signal(done);
  } copy]];
  [b finish];assert(signalWithin(handlerEnter,1000));
  assert(signalWithin(done,patched?2000:80)==patched);
  assert(finished(b.handlers,patched?2000:30)==patched);
 }else if(!strcmp(scenario,"public")||!strcmp(scenario,"local-failure")){
  b.failedLocally=!strcmp(scenario,"local-failure");
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer> u){
   (void)u;dispatch_semaphore_signal(handlerEnter);dispatch_semaphore_wait(release,DISPATCH_TIME_FOREVER);
  } copy]];
  auto waitgroup=dispatch_group_create();
  for(int i=0;i<4;i++)dispatch_group_async(waitgroup,global,^{[b waitUntilCompleted];});
  if(!b.failedLocally) for(int i=0;i<4;i++)assert(signalWithin(entered,1500));
  assert(!finished(waitgroup,40));
  [b finish];assert(signalWithin(handlerEnter,1500));assert(!finished(waitgroup,40));
  dispatch_semaphore_signal(release);assert(finished(waitgroup,1500));
 }else if(!strncmp(scenario,"queue-",6)){
  const bool concurrent=!strcmp(scenario,"queue-concurrent"),distinct=!strcmp(scenario,"queue-distinct"),child=!strcmp(scenario,"queue-child"),empty=!strcmp(scenario,"queue-empty"),changed=!strcmp(scenario,"queue-replaced"),local=!strcmp(scenario,"queue-local"),ordinary=!strcmp(scenario,"queue-ordinary");
  dispatch_queue_t target=concurrent?dispatch_queue_create("valid concurrent",DISPATCH_QUEUE_CONCURRENT):serial;
  dispatch_queue_t source=child?dispatch_queue_create_with_target("source child",DISPATCH_QUEUE_SERIAL,target):distinct?dispatch_queue_create("independent serial",DISPATCH_QUEUE_SERIAL):target;
  auto waiting=dispatch_semaphore_create(0),resumeA=dispatch_semaphore_create(0),bEntered=dispatch_semaphore_create(0),releaseB=dispatch_semaphore_create(0);
  NBCommandBuffer*a=[NBCommandBuffer new];a.queue.completionQueue=source;b.queue.completionQueue=target;b.failedLocally=local;
  auto waiter=^{
   dispatch_semaphore_signal(handlerEnter);dispatch_semaphore_wait(resumeA,DISPATCH_TIME_FOREVER);
   dispatch_semaphore_signal(waiting);[b waitUntilCompleted];dispatch_semaphore_signal(done);
  };
  if(ordinary)dispatch_async(source,waiter);
  else {
   [a.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;waiter();} copy]];
   [a finish];
  }
  assert(signalWithin(handlerEnter,1500));
  if(!empty)[b.completedHandlers addObject:[^(id<MTLCommandBuffer> u){
   (void)u;dispatch_semaphore_signal(bEntered);
   if(concurrent||distinct)dispatch_semaphore_wait(releaseB,DISPATCH_TIME_FOREVER);
  } copy]];
  if(local){
   dispatch_semaphore_signal(resumeA);assert(signalWithin(waiting,1500));assert(!signalWithin(done,35));
   [b finish];
  }else{
   [b finish];if(changed)b.queue.completionQueue=global;
   dispatch_semaphore_signal(resumeA);assert(signalWithin(waiting,1500));
  }
  if(concurrent||distinct){
   assert(signalWithin(bEntered,1500));assert(!signalWithin(done,40));dispatch_semaphore_signal(releaseB);
   assert(signalWithin(done,1500));
  }else {
   bool shouldWork=patched||empty;
   assert(signalWithin(done,shouldWork?1500:90)==shouldWork);
   if(shouldWork&&!empty)assert(signalWithin(bEntered,1500));
  }

 }else if(!strncmp(scenario,"ring",4)){
  int count=scenario[4]-'0';assert(count>=2 && count<=6);
  const bool inlineNested=strstr(scenario,"-nested");
  const bool broken=strstr(scenario,"-broken");
  assert(!(inlineNested&&broken));
  bool graphFixed=atoi(getenv("GRAPH_FIXED"));
  NSMutableArray<NBCommandBuffer *> *commands=[NSMutableArray array];
  for(int i=0;i<count;++i){
   NBCommandBuffer *cmd=[NBCommandBuffer new];cmd.queue.completionQueue=dispatch_queue_create("distinct",DISPATCH_QUEUE_SERIAL);
   [commands addObject:cmd];
  }
  auto arrived=dispatch_semaphore_create(0), go=dispatch_semaphore_create(0), ran=dispatch_semaphore_create(0);
  auto external=dispatch_group_create();auto check=dispatch_semaphore_create(0),tail=dispatch_semaphore_create(0);
  for(int i=0;i<count;++i){
   NBCommandBuffer *cmd=commands[i], *other=commands[(i+1)%count];
   BOOL tailWait=broken && i==count-1;
   void (^work)(void)=^{
    dispatch_semaphore_signal(arrived);dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);
    if(tailWait)dispatch_semaphore_wait(tail,DISPATCH_TIME_FOREVER);
    else [other waitUntilCompleted];
    dispatch_semaphore_signal(ran);
   };
   if(inlineNested && i==0){
    NBCommandBuffer *inner=[NBCommandBuffer new];
    [inner.completedHandlers addObject:[^(id<MTLCommandBuffer> cb){(void)cb;work();} copy]];
    [cmd.completedHandlers addObject:[^(id<MTLCommandBuffer> cb){(void)cb;[inner finish];} copy]];
   }else{
    [cmd.completedHandlers addObject:[^(id<MTLCommandBuffer> cb){(void)cb;work();} copy]];
   }
   dispatch_group_async(external,global,^{dispatch_semaphore_signal(check);[cmd waitUntilCompleted];});
  }
  for(int i=0;i<count;++i){assert(signalWithin(check,2000));[commands[i] finish];}
  for(int i=0;i<count;++i)assert(signalWithin(arrived,2000));
  assert(!finished(external,20));
  for(int i=0;i<count;++i)dispatch_semaphore_signal(go);
  if(broken){assert(!signalWithin(ran,35));assert(!finished(external,20));dispatch_semaphore_signal(tail);}
  if(graphFixed||broken){
   for(int i=0;i<count;++i)assert(signalWithin(ran,2000));
   assert(finished(external,2000));
  }else{
   assert(!signalWithin(ran,100));assert(!finished(external,30));
  }
 }else {return 2;}
 _Exit(0);
}}
