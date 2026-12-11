from pathlib import Path
import json,shutil,difflib,hashlib,subprocess
here=Path(__file__).resolve().parent;out=here.parent
old=out/'v195-pre-submit-abort-build'
src=old/'metal/NativeBridgeMetalFrontend.mm';baseline=old/'PongMetalBridge.dylib'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def one(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
s=src.read_text()
new=one(s,'static NSMutableSet *gInFlight;','''static NSMutableSet *gInFlight;
// The resource SPI waits for GPU/host ownership retirement. Its caller may be
// running on the very serial queue needed by public command-buffer handlers.
static pthread_mutex_t gResourceHandoffMutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gResourceHandoffChanged=PTHREAD_COND_INITIALIZER;''')
new=one(new,'@property(nonatomic) BOOL schedulingDelivered;','''@property(nonatomic) BOOL schedulingDelivered,resourceHandoffFinished;
@property(nonatomic) unsigned resourceHandoffWaiters;
- (void)waitForResourceHandoff;''')
new=one(new,'if(dependency!=0)[(id<MTLCommandBuffer>)commandBuffer waitUntilCompleted];','if(dependency!=0)[commandBuffer waitForResourceHandoff];')
new=one(new,' @synchronized(gInFlight){[gInFlight removeObject:self];}',''' @synchronized(gInFlight){[gInFlight removeObject:self];}
 // All terminal paths have processed host cache acquire, IOSurface writer
 // release, and resource retention cleanup before publishing this predicate.
 pthread_mutex_lock(&gResourceHandoffMutex);
 _resourceHandoffFinished=YES;
 if(_resourceHandoffWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);''')
new=one(new,'- (void)waitUntilCompleted {\n','''- (void)waitForResourceHandoff {
 pthread_mutex_lock(&gResourceHandoffMutex);
 ++_resourceHandoffWaiters;
 while(!_resourceHandoffFinished)
  pthread_cond_wait(&gResourceHandoffChanged,&gResourceHandoffMutex);
 --_resourceHandoffWaiters;
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)waitUntilCompleted {
''')
for variant,content in [('control',s),('candidate',new)]:
 directory=here/variant;directory.mkdir(exist_ok=True);(directory/src.name).write_text(content)
(here/'0001-wait-for-resource-handoff.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),'a/NativeBridgeMetalFrontend.mm','b/NativeBridgeMetalFrontend.mm')))
recipe=json.loads((out/'v158-metal-staging/bridge/build-command.json').read_text())
link_recipe=json.loads((out/'v188-candidate/runtime-build/recovered-metal-link-commands.json').read_text())['commands']['patched']
def tool(*args):return subprocess.check_output(['xcrun',*map(str,args)],text=True).splitlines()
cmds={};results={}
for variant,source in [('control',s),('candidate',new)]:
 dest=here/variant;dest.mkdir(exist_ok=True);path=dest/src.name;path.write_text(source)
 shutil.copyfile(src.parent/'PongSurfaceHandoff.h',dest/'PongSurfaceHandoff.h')
 obj=dest/'PongMetalFrontend.o'
 cmd=recipe['compile'].copy()
 cmd[cmd.index('-c')+1]=str(path);cmd[cmd.index('-o')+1]=str(obj)
 for i,x in enumerate(cmd):
  if x.startswith('-I'):cmd[i]='-I'+str(old/'headers')
 # Preserve the file identity in diagnostics from this isolated compile.
 cmd.insert(cmd.index('-c'),'-fmacro-prefix-map='+str(path)+'='+str(src))
 link=[v.replace('/v188-candidate/runtime-build/rust-recovery/', '/v194-gpu-cellular-candidate/runtime-build/rust-recovery/') for v in link_recipe];idx=next(i for i,v in enumerate(link) if v.endswith('PongMetalFrontend.o'));link[idx]=str(obj)
 product=dest/'PongMetalBridge.dylib';link[link.index('-o')+1]=str(product)
 cmds[variant]={'compile':cmd,'link':link};(here/'commands.json').write_text(json.dumps(cmds,indent=2)+'\n')
 if variant!='control' or not obj.exists() or sha(obj)!=sha(old/'metal/PongMetalFrontend.o'):subprocess.run(cmd,check=True)
 subprocess.run(link,check=True)
 subprocess.run(['/usr/bin/codesign','--force','--sign','-','--pagesize','4096',str(product)],check=True)
 subprocess.run(['/usr/bin/codesign','--verify','--strict',str(product)],check=True)
 results[variant]={'sha256':sha(product),'object_sha256':sha(obj),'uuid':tool('dwarfdump','--uuid',product)[0].split()[1],'bytes':product.stat().st_size,'source_sha256':sha(path)}
 assert tool('lipo','-archs',product)==['arm64'] and sorted(tool('nm','-gjU',product))==sorted(tool('nm','-gjU',baseline))
 assert tool('otool','-L',product)[1:]==tool('otool','-L',baseline)[1:] and tool('otool','-D',product)[1:]==tool('otool','-D',baseline)[1:]
 if variant=='control':
  print('control obj',sha(obj),sha(old/'metal/PongMetalFrontend.o'),'lib',sha(product),sha(baseline),flush=True)
  assert sha(obj)==sha(old/'metal/PongMetalFrontend.o'),'unexpected v195 compile'
  assert sha(product)==sha(baseline),'unexpected v195 link'
 (here/'products.json').write_text(json.dumps(results,indent=2)+'\n')
 print(variant,results[variant],flush=True)
