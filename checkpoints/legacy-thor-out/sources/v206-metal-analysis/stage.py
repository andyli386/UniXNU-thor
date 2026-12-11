from pathlib import Path
import difflib, hashlib, json, shutil, subprocess

here = Path(__file__).resolve().parent
base = here.parent / 'v204-gpu-freeze/submission-v3/candidate'
filename = 'NativeBridgeMetalFrontend.mm'
parent = (base / filename).read_text()
assert hashlib.sha256(parent.encode()).hexdigest() == '299d3347eff469749886c71d2adca3639ef915d098e74b47dbf5c3fcdd21d06f'
anchor = 'thread_local NBDeliveringCompletion *NBDeliveringCompletion::current=nullptr;'
helper = r"""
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
"""
assert parent.count(anchor)==1
old = ' dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);'
assert parent.count(old)==1
new = """ NBHandlerWait wait((__bridge const void *)self);
 if(!wait.begin()){
  NBLOG(@"native-metal: waitUntilCompleted refused a completed-handler cycle");
  return;
 }
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);"""
patched = parent.replace(anchor,anchor+'\n'+helper).replace(old,new)
(here/'0001-break-cross-queue-completion-cycles.patch').write_text(''.join(difflib.unified_diff(parent.splitlines(True),patched.splitlines(True),'a/'+filename,'b/'+filename)))
recipe = json.loads((base/'commands.json').read_bytes())
products = {}
for tag, text in [('control',parent),('candidate',patched)]:
 dest=here/tag
 dest.mkdir(exist_ok=True)
 (dest/filename).write_text(text)
 shutil.copy2(base/'PongSurfaceHandoff.h',dest/'PongSurfaceHandoff.h')
 cmd={key:[item.replace(str(base),str(dest)) for item in args] for key,args in recipe.items()}
 (dest/'commands.json').write_text(json.dumps(cmd,indent=2)+'\n')
 subprocess.run(cmd['compile'],check=True)
 subprocess.run(cmd['link'],check=True)
 lib=dest/'PongMetalBridge.dylib'
 subprocess.run(['codesign','-f','-s','-','--pagesize','4096',lib],check=True)
 subprocess.run(['codesign','--verify','--strict',lib],check=True)
 def lines(*args):return subprocess.check_output(list(args),text=True).splitlines()
 for opt in [('nm','-gjU'),('otool','-L')]:
  match = (lambda l: sorted(l)) if opt[0]=='nm' else (lambda l:l[1:])
  assert match(lines('xcrun',*opt,lib))==match(lines('xcrun',*opt,base/lib.name))
 sha=hashlib.sha256(lib.read_bytes()).hexdigest()
 if tag=='control':assert sha=='2a12a3b7d83479ea73e36c3eb60506cedcfc7bdecc5106ecefbb23be22f2352b'
 products[tag]={'sha256':sha,'uuid':lines('xcrun','dwarfdump','--uuid',lib)[0].split()[1]}
(here/'products.json').write_text(json.dumps(products,indent=2)+'\n')
