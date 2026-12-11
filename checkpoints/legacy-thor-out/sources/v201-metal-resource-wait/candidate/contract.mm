
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
static uint64_t nowUs(){return 1;}
static struct {void add(uint64_t){}} gTimeWaitCompleted,gTimeResourceWait;
static std::atomic<unsigned> gResourceChecks,gResourceSkipped,gpuWait,handlersRan;
static std::atomic<int> dependency;
static NSMutableSet *gInFlight;
static pthread_mutex_t gResourceHandoffMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gResourceHandoffChanged=PTHREAD_COND_INITIALIZER;
static dispatch_semaphore_t sawDependency;
struct Track {std::atomic<bool> gpu{false},returned{false};};
static bool nmb_command_buffer_wait(void *h,uint64_t){
 ++gpuWait; while(!((Track*)h)->gpu.load()) [NSThread sleepForTimeInterval:0.001];return true;
}
static int nmb_command_buffer_uses_buffer(void *,void *){dispatch_semaphore_signal(sawDependency);return dependency;}
static int nmb_command_buffer_uses_texture(void *,void *){dispatch_semaphore_signal(sawDependency);return dependency;}
static void waitForResource(id resource);
@interface NBBuffer:NSObject
@property void *handle;
- (void)waitUntilComplete;
@end
@implementation NBBuffer
- (void)waitUntilComplete {waitForResource(self);}
@end
@interface NBTexture:NSObject
@property void *handle;
- (void)waitUntilComplete;
@end
@implementation NBTexture
- (void)waitUntilComplete {waitForResource(self);}
@end
@interface NBQueue:NSObject
@property(atomic,strong) dispatch_queue_t completionQueue;
@end
@implementation NBQueue
@end
@interface NBCommandBuffer:NSObject {
@public Track tracked;
}
@property void *handle;
@property unsigned resourceHandoffWaiters;
@property BOOL committed,failedLocally,schedulingDelivered,resourceHandoffFinished;
@property(nonatomic,strong) NBQueue *queue;
@property(nonatomic,strong) NSMutableArray *completedHandlers,*scheduledHandlers;
@property(nonatomic,strong) dispatch_group_t handlers,schedulingHandlers,resourceHandoff;
- (void)waitUntilCompleted;
- (void)waitForResourceHandoff;
- (void)prepare;
- (void)finish;
@end
static void waitForResource(id resource) {
 const uint64_t began=nowUs();
 NSArray *pending;@synchronized(gInFlight){pending=gInFlight.allObjects;}
 for(NBCommandBuffer *commandBuffer in pending) {
  int dependency=-1;
  if([resource isKindOfClass:[NBBuffer class]])dependency=nmb_command_buffer_uses_buffer(commandBuffer.handle,[(NBBuffer *)resource handle]);
  else if([resource isKindOfClass:[NBTexture class]])dependency=nmb_command_buffer_uses_texture(commandBuffer.handle,[(NBTexture *)resource handle]);
  gResourceChecks++;
  // An unknown result retains the old conservative wait. False means no matching storage
  // (or GPU work already completed), not a fabricated completion for a pending dependency.
  if(dependency!=0)[commandBuffer waitForResourceHandoff];else gResourceSkipped++;
 }
 gTimeResourceWait.add(began);
}
@implementation NBCommandBuffer
- (void)prepare{
 self.committed=YES;self.handle=&tracked;
 self.handlers=dispatch_group_create();self.schedulingHandlers=dispatch_group_create();
 self.completedHandlers=[NSMutableArray array];self.scheduledHandlers=[NSMutableArray array];
 dispatch_group_enter(_handlers);dispatch_group_enter(_schedulingHandlers);
 @synchronized(gInFlight){[gInFlight addObject:self];}
}
- (void)finish{
 assert(tracked.gpu.load() || self.failedLocally);
 assert(tracked.returned); // test stands in for finished host acquire and release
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
 if(!self.failedLocally)nmb_command_buffer_wait(self.handle,0);
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);
 gTimeWaitCompleted.add(began);
}
@end
static bool within(dispatch_semaphore_t s,int ms){return !dispatch_semaphore_wait(s,dispatch_time(DISPATCH_TIME_NOW,(int64_t)ms*NSEC_PER_MSEC));}
static void pass(const char*s){puts(s);fflush(stdout);_Exit(0);}
int main(int argc,char**argv){@autoreleasepool{
 assert(argc==4);const bool patched=atoi(argv[1]);const char *mode=argv[2];dependency=atoi(argv[3]);
 const bool publicWait=!strcmp(mode,"public"), refuse=!strcmp(mode,"refusal"), multiple=!strcmp(mode,"multiple"),
 failed=!strcmp(mode,"terminal"), irrelevant=!strcmp(mode,"unrelated"), lateWaiter=!strcmp(mode,"latewaiter");
 gInFlight=[NSMutableSet set];sawDependency=dispatch_semaphore_create(0);
 auto q=dispatch_queue_create("com.apple.coreanimation.mtl_completion.test",DISPATCH_QUEUE_SERIAL);
 static int key; dispatch_queue_set_specific(q,&key,&key,nullptr);
 NBQueue*queue=[NBQueue new];queue.completionQueue=q;
 NBCommandBuffer*b=[NBCommandBuffer new];b.queue=queue;[b prepare];b.failedLocally=refuse;
 NBCommandBuffer*c=multiple?[NBCommandBuffer new]:nil;if(c){c.queue=queue;[c prepare];}
 id r=multiple?(id)[NBTexture new]:(id)[NBBuffer new];[r setHandle:(void*)1];
 auto finished=dispatch_semaphore_create(0), handlerStarted=dispatch_semaphore_create(0), allowHandler=dispatch_semaphore_create(0);
 auto entered=dispatch_semaphore_create(0);
 for(NBCommandBuffer *cmd in c?@[b,c]:@[b]) {
  for(int i=0;i<2;i++)[cmd.completedHandlers addObject:[^(id<MTLCommandBuffer>){
   assert(dispatch_get_specific(&key)==&key && cmd->tracked.returned);
   handlersRan++;dispatch_semaphore_signal(handlerStarted);
   if(publicWait)dispatch_semaphore_wait(allowHandler,DISPATCH_TIME_FOREVER);
  } copy]];
 }
 auto waiter=^{
   dispatch_semaphore_signal(entered);
   if(publicWait)[b waitUntilCompleted];else [r waitUntilComplete];
   dispatch_semaphore_signal(finished);
 };
 if(lateWaiter){
  b->tracked.gpu=true;b->tracked.returned=true;[b finish];
  assert(!gInFlight.count);[r waitUntilComplete];assert(!gResourceChecks);pass("late resource waiter sees retired set");
 }
 dispatch_async(publicWait?dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0):q,waiter);
 assert(within(entered,1500));
 if(!publicWait)assert(within(sawDependency,1500));
 if(irrelevant){assert(within(finished,1500));assert(!b->tracked.gpu && !b->tracked.returned);pass("unrelated resource skips");}
 assert(!within(finished,50)); // producer neither submitted/finished nor released its surface
 b->tracked.gpu=!refuse;if(c)c->tracked.gpu=true;
 assert(!within(finished,50)); // genuine GPU completion alone is insufficient
 b->tracked.returned=true;[b finish]; // host acquire + IOSurface release have now passed
 if(c){assert(!within(finished,50));c->tracked.returned=true;[c finish];}
 if(publicWait){
  assert(within(handlerStarted,1500) && !within(finished,50));dispatch_semaphore_signal(allowHandler);
  assert(within(handlerStarted,1500) && !within(finished,50));dispatch_semaphore_signal(allowHandler);
  assert(within(finished,1500) && handlersRan==2);pass("public command waits for both completion handlers");
 }
 if(!patched){assert(!within(finished,120) && !handlersRan);pass("baseline resource deadlocks on same serial queue after GPU and ownership retirement");}
 assert(within(finished,1500));for(int i=0;i<(c?4:2);i++)assert(within(handlerStarted,1500));
 if(failed)pass("terminal failure cleanup releases resource waiter");
 pass("resource waiter returned after all writers retired; original handlers then ran on requested queue");
}}
