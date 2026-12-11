from pathlib import Path
import subprocess as sp,json,os,shlex,hashlib,difflib,shutil
p=Path(__file__).resolve().parent;o=p.parent
rel='src/vulkan/runtime/vk_sync_timeline.c';bn='libvulkan_freedreno.dylib'
base=o/'v159-turnip-staging/mesa-prepared';source=base/rel;s=source.read_text()
def sub(a,b,n):
 global s
 assert s.count(a)==n,a
 s=s.replace(a,b)
sub('                           bool drain)', '                           bool drain, uint64_t through)',2)
sub('vk_sync_timeline_gc_locked(device, state, true)', 'vk_sync_timeline_gc_locked(device, state, true, UINT64_MAX)',3)
sub('vk_sync_timeline_gc_locked(device, state, false);','vk_sync_timeline_gc_locked(device, state, false, UINT64_MAX);',2)
k=s.index('vk_sync_timeline_wait_locked(')
s=s[:k]+s[k:].replace('vk_sync_timeline_gc_locked(device, state, false, UINT64_MAX);','vk_sync_timeline_gc_locked(device, state, false, wait_value);',1)
sub('''      /* state->highest_pending is only incremented once submission has''','''      /* A wait for a particular point need not poll newer submissions.
       * On Darwin even a zero-time fence check may acquire imported pages.
       * Allocation, counter reads and teardown still collect all ready points. */
      if (state->highest_past >= through)
         return VK_SUCCESS;

      /* state->highest_pending is only incremented once submission has''',1)
old=source.read_text();(p/'0001-bound-specific-timeline-waits.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
j=json.load(open(o/'v200-turnip-timeout/commands.json'))['candidate'];cwd=Path(j['cwd'])
db=json.load(open(cwd/'compile_commands.json'));rec=next(c for c in db if c['file'].endswith('/vk_sync_timeline.c'))
librel='src/vulkan/runtime/libvulkan_lite_runtime.a';oldlib=cwd/librel;oldobj=cwd/rec['output'];backend=o/'v212-turnip-waitany/candidate/tu_knl_darwin.cc.o'
sdk=sp.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True).strip()
tool=lambda prog: sp.check_output(['xcrun','-f',prog],text=True).strip()
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
shipped=o/'v225-unified/runtime'/bn
env={**os.environ,'ZERO_AR_DATE':'1'}
def run(args,**kwargs):sp.run(args,check=True,cwd=cwd,env=env,**kwargs)
def link(d,archive):
 cmd=j['link'].copy();cmd[cmd.index('-o')+1]=str(d/bn);cmd[cmd.index('-isysroot')+1]=sdk
 cmd=[str(backend) if 'v200-turnip-timeout/candidate/tu_knl_darwin.cc.o' in a else str(archive) if a==librel else a for a in cmd];run(cmd)
 run(['codesign','--force','--sign','-','--pagesize','4096',str(d/bn)]);run(['codesign','--verify','--strict',str(d/bn)])
libfn='libvulkan_lite_runtime.a'; report={}
for name,content in [('control',old),('candidate',s)]:
 d=p/name;d.mkdir(exist_ok=True)
 newsrc=d/source.name;newsrc.write_text(content)
 overlay={'version':0,'use-external-names':False,'roots':[{'type':'file','name':str(source),'external-contents':str(newsrc)}]}
 ov=d/'overlay.json';ov.write_text(json.dumps(overlay))
 obj=d/oldobj.name;cmd=shlex.split(rec['command'])
 for flag,arg in [('-isysroot',sdk),('-MF',str(d/'timeline.d')),('-o',str(obj))]:cmd[cmd.index(flag)+1]=arg
 # Keep the input pathname identical, including C assertion diagnostics.
 cmd += ['-ivfsoverlay',str(ov)]
 run(cmd)
 archive=d/libfn;shutil.copy2(oldlib,archive)
 if name=='control':
  link(d,oldlib)
  assert (d/bn).read_bytes()==shipped.read_bytes(),('control link',sha(d/bn),sha(shipped))
  (d/'original-link.sha256').write_text(sha(shipped)+'\n')
 run([tool('ar'),'rcs',str(archive),str(obj)])
 link(d,archive)
 api=lambda path:sp.check_output(['xcrun','nm','-gju',str(path)],text=True).splitlines()
 assert sorted(api(d/bn))==sorted(api(shipped))
 assert sp.check_output(['xcrun','lipo','-archs',str(d/bn)],text=True).strip()=='arm64'
 report[name]=dict(binary_sha256=sha(d/bn),object_sha256=sha(obj),original_object_sha256=sha(oldobj),bytes=(d/bn).stat().st_size)
 (p/'turnip-build.json').write_text(json.dumps(report,indent=2)+'\n')
 if name=='control':assert (d/bn).read_bytes()==shipped.read_bytes(),('full compiled control',sha(d/bn),sha(shipped))
 else:assert (d/bn).read_bytes()!=shipped.read_bytes()
