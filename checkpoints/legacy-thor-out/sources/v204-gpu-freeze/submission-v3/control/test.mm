
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#define NBLOG(...) do {} while(false)
static uint64_t nowUs(){return 1;}
static struct { void add(uint64_t){} } gTimeWaitCompleted;
static std::atomic<int> mode{0},waits{0};
static dispatch_semaphore_t entered;
static int nmb_command_buffer_wait(void *,uint64_t){
 ++waits; dispatch_semaphore_signal(entered);return mode.load();
}
static NSMutableSet *gInFlight;
static pthread_mutex_t gResourceHandoffMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gResourceHandoffChanged=PTHREAD_COND_INITIALIZER;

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

- (void)waitUntilCompleted;
- (void)finish;
@end

@implementation NBCommandBuffer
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
 pthread_mutex_lock(&gResourceHandoffMutex);
 _resourceHandoffFinished=YES;
 if(_resourceHandoffWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
 NSArray *completedHandlers;
 @synchronized(self){
  // A frontend refusal or a failed submission never scheduled. Unblock its waiter without inventing a scheduled event.
  if(!_schedulingDelivered){_schedulingDelivered=YES;[_scheduledHandlers removeAllObjects];dispatch_group_leave(_schedulingHandlers);}
  completedHandlers=[_completedHandlers copy];[_completedHandlers removeAllObjects];
 }
 void (^run)(void)=^{
  for(MTLCommandBufferHandler block in completedHandlers)block((id<MTLCommandBuffer>)self);
  dispatch_group_leave(self->_handlers);
 };
 dispatch_queue_t queue=_queue.completionQueue;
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
 if(!self.failedLocally)nmb_command_buffer_wait(_handle,0);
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
 if(!strcmp(scenario,"rust-refusal")){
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
 }else {return 2;}
 _Exit(0);
}}
