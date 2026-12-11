from pathlib import Path
import subprocess,sys
here=Path(__file__).resolve().parent
src=here/'candidate/contract.mm'
body=r'''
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
'''
p=here/'candidate/stress.mm';p.write_text(src.read_text().split('int main(int argc')[0]+body)
exe=p.with_suffix('')
subprocess.run(['xcrun','clang++','-arch','arm64','-fobjc-arc','-fblocks','-std=c++17','-framework','Foundation','-framework','Metal','-fsanitize=address,undefined',str(p),'-o',str(exe)],check=True)
subprocess.run([str(exe)],check=True,timeout=60)
for target,fixed in [('control',0),('candidate',1)]:
 for i in range(20):
  subprocess.run([str(here/target/'contract'),str(fixed),'resource',str(1 if i%2==0 else -1)],stdout=subprocess.DEVNULL,check=True,timeout=5)
 print(target,'20/20 same serial queue cycles (10 known dependencies, 10 unknown), expected outcome',flush=True)
