from pathlib import Path
import hashlib,json,subprocess,difflib,os
p=Path(__file__).resolve().parent
o=p.parent.parent;base=o/'v206-metal-analysis/candidate';rust=o/'v209-metal-shadows'
h=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def cmd(*a):return subprocess.check_output(a,text=True)
control=base/'NativeBridgeMetalFrontend.mm'
s=control.read_text()
block=''' NBHandlerWait wait((__bridge const void *)self);
 if(!wait.begin()){
  NBLOG(@"native-metal: waitUntilCompleted refused a completed-handler cycle");
  return;
 }
'''
old=s.index('- (void)waitUntilCompleted {');end=s.index('- (void)waitUntilScheduled {',old)
method=s[old:end];assert method.count(block)==1
needle=' // A runtime refusal (own handler, dependency cycle, thread cap or process'
m=method.replace(block,'').replace(needle,''' // An inline handler keeps its native completion gate closed until it
 // returns. Record the dependency before waiting on either completion gate.
'''+block+needle)
new=s[:old]+m+s[end:];new=new.replace('// The native completion gate is already open and cannot see these GCD waits.','// The runtime cannot see callers dispatched to client completion queues.').replace('// in dispatch_group_wait, each active handler frame has one outgoing wait.','// waiting for completion, each active handler frame has one outgoing wait.')
newpath=p/'NativeBridgeMetalFrontend.mm';newpath.write_text(new)
(p/'0001-register-handler-dependencies-before-native-waits.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),fromfile='a/NativeBridgeMetalFrontend.mm',tofile='b/NativeBridgeMetalFrontend.mm')))
ref=json.loads((rust/'candidate-receipt.json').read_text())
archive=Path(ref['rust_archive']['path'])
assert h(archive)==ref['rust_archive']['sha256']
assert h(base/'PongMetalFrontend.o')==ref['objc_object_sha256']
deployed=o/'v213-unified/runtime/PongMetalBridge.dylib'
assert h(deployed)==ref['sha256']
args=json.loads((base/'commands.json').read_text())['compile']
sdk=cmd('xcrun','--sdk','iphoneos','--show-sdk-path').strip()
def compile_file(src,obj):
 a=[v.replace(str(control),str(src)).replace(str(base/'PongMetalFrontend.o'),str(obj)) for v in args]
 a[a.index('-isysroot')+1]=sdk;a+=['-I',str(base)]
 subprocess.run(a,check=True)
def link(obj,dst):
 a=[v.replace(str(base/'PongMetalFrontend.o'),str(obj)) for v in ref['link']];a[a.index('-isysroot')+1]=sdk;a[-1]=str(dst)
 subprocess.run(a,check=True);subprocess.run(['codesign','-f','-s','-','--pagesize','4096',dst],check=True);subprocess.run(['codesign','--verify','--strict',dst],check=True)
def sec(f):
 import struct
 b=f.read_bytes();n=struct.unpack_from('<I',b,16)[0];pos=32;out={}
 for _ in range(n):
  ct,cs=struct.unpack_from('<II',b,pos)
  if ct==25:
   num=struct.unpack_from('<I',b,pos+64)[0]
   for j in range(num):
    k=pos+72+j*80;name=b[k:k+16].strip(b'\0').decode();sg=b[k+16:k+32].strip(b'\0').decode()
    ad,l,off=struct.unpack_from('<QQI',b,k+32)
    if off and (sg=='__TEXT' or name=='__objc_methlist'):out[(sg,name)]=hashlib.sha256(b[off:off+l]).hexdigest()
  pos+=cs
 return out
compile_file(control,p/'control.o');assert sec(p/'control.o')==sec(base/'PongMetalFrontend.o')
compile_file(newpath,p/'candidate.o')
link(base/'PongMetalFrontend.o',p/'control.dylib');link(p/'candidate.o',p/'PongMetalBridge.dylib')
def names(mode,path):return sorted(cmd('xcrun','nm',mode,path).splitlines())
dll=p/'PongMetalBridge.dylib';control_dll=p/'control.dylib'
a,b=sec(deployed),sec(control_dll)
assert a.keys()==b.keys()
relink_changes=[key for key in a if a[key]!=b[key]]
assert set(relink_changes)<= {('__TEXT','__stubs'),('__TEXT','__objc_stubs')}
for opt in ['-gjU','-gju']: assert names(opt,deployed)==names(opt,dll)
def libs(path):return cmd('xcrun','otool','-L',path).splitlines()[1:]
assert libs(deployed)==libs(dll)
assert sec(deployed)[('__TEXT','__text')]!=sec(dll)[('__TEXT','__text')]
m={'baseline_sha256':h(deployed),'baseline_uuid':cmd('xcrun','dwarfdump','--uuid',deployed).split()[1],'candidate_sha256':h(dll),'candidate_uuid':cmd('xcrun','dwarfdump','--uuid',dll).split()[1],'control_code_and_constants_equal':True,'control_relink_stub_differences':relink_changes,'unchanged_rust_archive':h(archive),'baseline_source_sha256':h(control),'candidate_source_sha256':h(newpath),'imports':len(names('-gju',dll)),'exports':len(names('-gjU',dll)),'runtime_control_sha256':h(control_dll),'signature':'codesign --verify --strict','bytes':dll.stat().st_size}
(p/'build.json').write_text(json.dumps(m,indent=2)+'\n');print(m)
