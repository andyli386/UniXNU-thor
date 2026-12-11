from pathlib import Path
import subprocess
import json
here=Path(__file__).resolve().parent
def function(s,signature):
 at=s.index(signature)
 return s[at:s.index('\n}',at)+2]
# Host GCD and the exact compiled production Objective-C methods. The interop
# stub models the documented Rust return codes and allows GPU and callback
# completion to be advanced independently.
template=r'''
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
MARKER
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
QUEUEHELPER
@implementation NBCommandBuffer
- (instancetype)init {
 self=[super init];if(self){
  _committed=YES;_submissionDecided=true;_queue=[NBQueue new];_completedHandlers=[NSMutableArray array];_scheduledHandlers=[NSMutableArray array];_handlers=dispatch_group_create();_schedulingHandlers=dispatch_group_create();dispatch_group_enter(_handlers);dispatch_group_enter(_schedulingHandlers);
  @synchronized(gInFlight){[gInFlight addObject:self];}
 }return self;
}
- (void)finish {
 FINISH
}
HANDOFF_METHOD
WAIT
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
'''
results={}
for variant in ('control','candidate'):
 d=here/variant;s=(d/'NativeBridgeMetalFrontend.mm').read_text()
 marker=s[s.index('struct NBDeliveringCompletion {'):s.index('::current=nullptr;')+len('::current=nullptr;')] if 'struct NBDeliveringCompletion {' in s else ''
 start=s.index(' @synchronized(gInFlight){[gInFlight removeObject:self];}');end=s.index(' // Transport only',start)
 body=template.replace('MARKER',marker).replace(' FINISH',s[start:end]).replace('\nWAIT\n','\n'+function(s,'- (void)waitUntilCompleted {')+'\n')
 qmarker=function(s,'static NSObject *serialCompletionMarker(dispatch_queue_t queue) {') if 'static NSObject *serialCompletionMarker' in s else ''
 body=body.replace('QUEUEHELPER',qmarker).replace('HANDOFF_METHOD',function(s,'- (void)waitForResourceHandoff {'))
 if 'bool _submissionDecided;' in s:
  here_methods=function(s,'- (void)publishSubmissionDecision {')+'\n'+function(s,'- (void)waitForSubmissionDecision {')
  body=body.replace('@implementation NBCommandBuffer','@implementation NBCommandBuffer\n'+here_methods)
 else:body=body.replace('- (void)waitForSubmissionDecision;\n- (void)publishSubmissionDecision;','')
 (d/'test.mm').write_text(body)
 exe=d/'test'
 subprocess.run(['xcrun','clang++','-arch','arm64','-fobjc-arc','-fblocks','-std=c++17','-framework','Foundation','-framework','Metal','-fsanitize=address,undefined',d/'test.mm','-o',exe],check=True)
 counts={}
 for case in ('rust-refusal','own','nested','public','local-failure','queue-serial','queue-concurrent','queue-distinct','queue-child','queue-empty','queue-replaced','queue-local','queue-ordinary'):
  for i in range(12):subprocess.run([exe,'1' if variant=='candidate' else '0',case],check=True,timeout=5)
  counts[case]=12
  print(variant,case,counts[case],flush=True)
 results[variant]=counts
(here/'test-results.json').write_text(json.dumps(results,indent=2)+'\n')
