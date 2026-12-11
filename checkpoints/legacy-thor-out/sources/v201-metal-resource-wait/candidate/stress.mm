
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

int main(){@autoreleasepool {
 gInFlight=[NSMutableSet set];sawDependency=dispatch_semaphore_create(0);dependency=1;
 auto workers=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
 auto serial=dispatch_queue_create("com.apple.coreanimation.mtl_completion.stress",DISPATCH_QUEUE_SERIAL);
 for(int i=0;i<300;++i) {@autoreleasepool{
  NBQueue* queue=[NBQueue new];queue.completionQueue=serial;
  NBCommandBuffer*b=[NBCommandBuffer new];b.queue=queue;[b prepare];
  NBTexture*texture=[NBTexture new];NBBuffer*buffer=[NBBuffer new];texture.handle=(void*)1;buffer.handle=(void*)2;
  dispatch_group_t waiters=dispatch_group_create();auto started=dispatch_semaphore_create(0);
  auto firstHandler=dispatch_semaphore_create(0),secondHandler=dispatch_semaphore_create(0);
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer>){dispatch_semaphore_signal(firstHandler);} copy]];
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer>){dispatch_semaphore_signal(secondHandler);} copy]];
  if(i%3==2){b->tracked.gpu=true;b->tracked.returned=true;[b finish];}
  for(int j=0;j<3;j++){
   id r=j==1?(id)texture:(id)buffer;
   dispatch_group_async(waiters,j==0?serial:workers,^{
    dispatch_semaphore_signal(started);
    if(j==2)[b waitForResourceHandoff];else [r waitUntilComplete];
    assert(b->tracked.returned.load());
   });
  }
  if(i%3!=2){
   if(i%3==0){ // all entrants have begun; broadcast without completion to exercise predicate
    for(int j=0;j<3;j++) assert(within(started,1000));
    pthread_mutex_lock(&gResourceHandoffMutex);pthread_cond_broadcast(&gResourceHandoffChanged);pthread_mutex_unlock(&gResourceHandoffMutex);
   }
   b->tracked.gpu=true;
   b->tracked.returned=true;[b finish];
  }
  assert(!dispatch_group_wait(waiters,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC)));
  assert(within(firstHandler,1000)&&within(secondHandler,1000));
 }}
 puts("300 iterations, 900 resource/direct-snapshot waiters, 600 callbacks: registered/overlapping/already-retired handoffs passed");
}}
