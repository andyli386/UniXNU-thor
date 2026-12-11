import difflib
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
baseline = here.parent.parent / 'v201-metal-resource-wait/candidate'
staged = here.parent.parent / 'v203-display-120hz/runtime/PongMetalBridge.dylib'
source_name = 'NativeBridgeMetalFrontend.mm'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_once(text, search, replacement):
    assert text.count(search) == 1, search
    return text.replace(search, replacement)

old = (baseline / source_name).read_text()
new = replace_once(old, 'static NSMutableSet *gInFlight;', '''static NSMutableSet *gInFlight;
// Client handlers can run on a caller-provided GCD queue outside the Rust
// callback context. Keep the set of nested completions on this thread so an
// inner handler cannot wait for an outer handler to return.
namespace {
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
}''')
new = replace_once(new, '  for(MTLCommandBufferHandler block in completedHandlers)', '''  NBDeliveringCompletion delivering((__bridge const void *)self);
  for(MTLCommandBufferHandler block in completedHandlers)''')
new = replace_once(new, ' if(!self.failedLocally)nmb_command_buffer_wait(_handle,0);', ''' // Our own GCD-dispatched handler is part of _handlers. The runtime may
 // already be done, but the group cannot finish until this call returns.
 if(NBDeliveringCompletion::contains((__bridge const void *)self)){
  NBLOG(@"native-metal: waitUntilCompleted refused inside its own completed handler");
  return;
 }
 // A runtime refusal (own handler, dependency cycle, thread cap or process
 // exit) means this thread cannot make the requested wait safely. Waiting
 // again on the frontend group would reintroduce the rejected deadlock.
 if(!self.failedLocally && nmb_command_buffer_wait(_handle,0)!=0){
  NBLOG(@"native-metal: waitUntilCompleted refused: %@",lastError());
  return;
 }''')
new = replace_once(new, '@property(nonatomic,strong) dispatch_group_t handlers;', '@property(atomic,strong) NSObject *serialHandlerMarker;\n@property(nonatomic,strong) dispatch_group_t handlers;')
new = replace_once(new, 'static void waitForResource(id resource) {','''// Each actual serial handler destination has a distinct dispatch-specific key.
// A lookup searches the current queue's target hierarchy. The marker carries
// no reference to its queue and never changes once installed.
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
static void waitForResource(id resource) {''')
handoff=''' pthread_mutex_lock(&gResourceHandoffMutex);
 _resourceHandoffFinished=YES;
 if(_resourceHandoffWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
'''
new=replace_once(new, handoff,'')
where=' void (^run)(void)=^{\n  NBDeliveringCompletion delivering'
new=replace_once(new,where,''' // Capture the actual destination together with its handlers. A queue's
 // completionQueue property may be reassigned after this publication.
 dispatch_queue_t queue=_queue.completionQueue;
 self.serialHandlerMarker=completedHandlers.count?serialCompletionMarker(queue):nil;
'''+handoff+where)
new=replace_once(new,' dispatch_queue_t queue=_queue.completionQueue;\n // An empty handler list',' // An empty handler list')
new=replace_once(new,' dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);',''' // Locally refused commands have no runtime completion gate. Wait until
 // host cleanup and handler destination publication have both taken place.
 if(self.failedLocally)[self waitForResourceHandoff];
 NSObject *marker=self.serialHandlerMarker;
 const void *key=(__bridge const void *)marker;
 if(key && dispatch_get_specific(key)==key &&
    dispatch_group_wait(_handlers,DISPATCH_TIME_NOW)!=0){
  NBLOG(@"native-metal: waitUntilCompleted refused on its serial completion queue");
  return;
 }
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);''')
(here / '0001-preserve-completion-wait-refusals.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+source_name,'b/'+source_name)))
recipe=json.loads((baseline.parent/'commands.json').read_text())['candidate']
assert sha(baseline/'PongMetalBridge.dylib')==sha(staged)=='7d2006f963e9907778fbffe422797e7e99ba0a82c12340ae90f669f003ef489c'
def tool(*cmd):
 return subprocess.check_output(['xcrun',*map(str,cmd)],text=True).splitlines()
products={}
for variant,content in [('control',old),('candidate',new)]:
 dest=here/variant
 dest.mkdir(exist_ok=True)
 shutil.copy2(baseline/'PongSurfaceHandoff.h',dest/'PongSurfaceHandoff.h')
 path=dest/source_name
 path.write_text(content)
 compile=[v.replace(str(baseline),str(dest)) for v in recipe['compile']]
 link=[v.replace(str(baseline),str(dest)) for v in recipe['link']]
 (dest/'commands.json').write_text(json.dumps({'compile':compile,'link':link},indent=2)+'\n')
 subprocess.run(compile,check=True)
 subprocess.run(link,check=True)
 lib=dest/'PongMetalBridge.dylib'
 subprocess.run(['/usr/bin/codesign','--force','--sign','-','--pagesize','4096',lib],check=True)
 subprocess.run(['/usr/bin/codesign','--verify','--strict',lib],check=True)
 assert tool('lipo','-archs',lib)==['arm64']
 assert sorted(tool('nm','-gjU',lib))==sorted(tool('nm','-gjU',staged))
 assert tool('otool','-L',lib)[1:]==tool('otool','-L',staged)[1:]
 obj=dest/'PongMetalFrontend.o'
 if variant=='control':
  assert sha(obj)==sha(baseline/'PongMetalFrontend.o') and sha(lib)==sha(staged)
 products[variant]={'sha256':sha(lib),'uuid':tool('dwarfdump','--uuid',lib)[0].split()[1],'source_sha256':sha(path),'object_sha256':sha(obj),'bytes':lib.stat().st_size}
 print(variant,products[variant],flush=True)
(here/'products.json').write_text(json.dumps(products,indent=2)+'\n')
