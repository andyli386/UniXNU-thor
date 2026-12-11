"""Run exact v204 and candidate dispatch paths on ARM64 libdispatch with ASan/UBSan."""
import ast,json,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
source=(here.parent/'v204-gpu-freeze/submission-v3/matrix.py').read_text()
tree=ast.parse(source)
template=ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='template'))
def method(s,sig):
 start=s.index(sig)
 return s[start:s.index('\n}',start)+2]
template=template.replace('#include <atomic>','#include <atomic>\n#include <mutex>')
at=' }else {return 2;}'
assert template.count(at)==1
template=template.replace(at,r'''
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
 }else {return 2;}''')
counts={}
for variant in ('control','candidate'):
 d=here/variant
 s=(d/'NativeBridgeMetalFrontend.mm').read_text()
 first=s.index('struct NBDeliveringCompletion {')
 last=s.index('\n}\n// The resource SPI',first)
 marker=s[first:last]
 start=s.index(' @synchronized(gInFlight){[gInFlight removeObject:self];}')
 end=s.index(' // Transport only',start)
 body=template.replace('MARKER',marker).replace(' FINISH',s[start:end]).replace('\nWAIT\n','\n'+method(s,'- (void)waitUntilCompleted {')+'\n')
 body=body.replace('QUEUEHELPER',method(s,'static NSObject *serialCompletionMarker(dispatch_queue_t queue) {'))
 body=body.replace('HANDOFF_METHOD',method(s,'- (void)waitForResourceHandoff {'))
 methods=method(s,'- (void)publishSubmissionDecision {')+'\n'+method(s,'- (void)waitForSubmissionDecision {')
 body=body.replace('@implementation NBCommandBuffer','@implementation NBCommandBuffer\n'+methods)
 (d/'test.mm').write_text(body)
 x=d/'test'
 subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fobjc-arc','-fblocks','-framework','Foundation','-framework','Metal','-fsanitize=address,undefined',d/'test.mm','-o',x],check=True)
 import os
 env={**os.environ,'GRAPH_FIXED':str(int(variant=='candidate'))}
 cases=('ring2','ring3','ring6','ring3-nested','ring3-broken','rust-refusal','own','nested','public','local-failure','queue-serial','queue-concurrent','queue-distinct','queue-child','queue-empty','queue-replaced','queue-local','queue-ordinary')
 out={}
 for case in cases:
  for i in range(6):
   subprocess.run([x,'1',case],check=True,timeout=8,env=env)
  out[case]=6
  print(variant,case,'6/6',flush=True)
 counts[variant]=out
(here/'test-results.json').write_text(json.dumps(counts,indent=2)+'\n')
