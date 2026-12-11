#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <atomic>
#include <cstdio>
static uint64_t nowUs(){return 1;}
static struct {void add(uint64_t){}} gTimeWaitCompleted;
static std::atomic<unsigned> gpuWait,ran;
static bool nmb_command_buffer_wait(void *,uint64_t){++gpuWait;return true;}
@interface NBQueue : NSObject
@property(atomic,strong) dispatch_queue_t completionQueue;
@end
@implementation NBQueue
@end
@interface NBCommandBuffer : NSObject {
    void *_handle;
}
@property BOOL committed,failedLocally,schedulingDelivered;
@property(nonatomic,strong) NBQueue *queue;
@property(nonatomic,strong) NSMutableArray *completedHandlers,*scheduledHandlers;
@property(nonatomic,strong) dispatch_group_t handlers,schedulingHandlers;
- (void)prepare;
- (void)finish;
- (void)waitUntilCompleted;
@end
@implementation NBCommandBuffer
- (void)prepare {
 self.committed=YES;self.handlers=dispatch_group_create();self.schedulingHandlers=dispatch_group_create();
 self.completedHandlers=[NSMutableArray array];self.scheduledHandlers=[NSMutableArray array];
 dispatch_group_enter(_handlers);dispatch_group_enter(_schedulingHandlers);
}
- (void)finish {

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
- (void)waitUntilCompleted {
 if(!self.committed)return;
 const uint64_t began=nowUs();
 if(!self.failedLocally)nmb_command_buffer_wait(_handle,0);
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);
 gTimeWaitCompleted.add(began);
}
@end
int main(int argc,char **argv){@autoreleasepool {
 if(argc!=6) return 8;
 bool same=atoi(argv[1]), handler=atoi(argv[2]), real_callback=atoi(argv[3]),localFail=atoi(argv[4]),fixed=atoi(argv[5]);
 dispatch_queue_t q=dispatch_queue_create("client-mtl-completion",DISPATCH_QUEUE_SERIAL);
 NBQueue *obj=[NBQueue new];obj.completionQueue=q;
 NBCommandBuffer *b=[NBCommandBuffer new];b.queue=obj;[b prepare];
 b.failedLocally=localFail;
 static int queueKey;
 dispatch_queue_set_specific(q,&queueKey,&queueKey,nullptr);
 dispatch_semaphore_t handlerStarted=dispatch_semaphore_create(0),allowHandlerReturn=dispatch_semaphore_create(0);
 __block bool handlerOnQueue=false;
 if(handler)[b.completedHandlers addObject:[^(id<MTLCommandBuffer>){
     handlerOnQueue=dispatch_get_specific(&queueKey)==&queueKey;
     dispatch_semaphore_signal(handlerStarted);
     dispatch_semaphore_wait(allowHandlerReturn,DISPATCH_TIME_FOREVER);
     ++ran;
 } copy]];
 dispatch_semaphore_t inside=dispatch_semaphore_create(0), start=dispatch_semaphore_create(0),done=dispatch_semaphore_create(0);
 void (^client)(void)=^{
    dispatch_semaphore_signal(inside);
    dispatch_semaphore_wait(start,DISPATCH_TIME_FOREVER);
    [b waitUntilCompleted];
    dispatch_semaphore_signal(done);
 };
 if(real_callback){
     NBCommandBuffer *a=[NBCommandBuffer new];a.queue=obj;[a prepare];
     [a.completedHandlers addObject:[^(id<MTLCommandBuffer>){client();} copy]];
     [a finish];
 } else {
     dispatch_async(same?q:dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),client);
 }
 if(dispatch_semaphore_wait(inside,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)))return 7;
 [b finish];
 const bool scheduleGroupDone=!dispatch_group_wait(b.schedulingHandlers,DISPATCH_TIME_NOW);
 dispatch_semaphore_signal(start);
 const bool cycle=(same||real_callback)&&(!fixed||handler);
 bool wrongOrder=false;
 if(handler&&!cycle){
     if(dispatch_semaphore_wait(handlerStarted,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)))return 6;
     if(dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,50*NSEC_PER_MSEC))==0)wrongOrder=true;
     dispatch_semaphore_signal(allowHandlerReturn);
 }
 const bool stuck=dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,120*NSEC_PER_MSEC))!=0;
 printf("fixed=%d local_refusal=%d same=%d A_handler=%d B_handlers=%d native_wait_calls=%u handlers_ran=%u handler_on_requested_queue=%d returned_before_handler=%d schedule_group_done=%d waiter=%s\n",
   fixed,localFail,same,real_callback,handler,gpuWait.load(),ran.load(),handlerOnQueue,wrongOrder,scheduleGroupDone,stuck?"blocked":"returned");
 return !(gpuWait==unsigned(!localFail) && stuck==cycle && ran==unsigned(handler&&!stuck) &&
       handlerOnQueue==bool(handler&&!cycle) && !wrongOrder && scheduleGroupDone);
}}
