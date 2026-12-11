from pathlib import Path
import difflib, json, subprocess
p=Path(__file__).resolve().parent
b=p.parent/'v223-unified/build-tree'
path='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
src=b/'.cache/xnu-work'/path
old=src.read_text()
h=(p/'scanout-backing.inc').read_text()
needle='/* A swap\'s surfaces onto the panel, once the GPU is done with them. */'
assert old.count(needle)==1
new=old.replace(needle,'#if XNU_PONG_ADRENO_PLATFORM\n'+h+'#endif\n\n'+needle)
needle='\treaders.release();\n\tthorPresentStage(ThorPresentPhase::Finish);'
assert new.count(needle)==1
new=new.replace(needle,'\treaders.release();\n\tif (exactNativeSample && desktop) {\n\t\tthorRecordScanoutBacking(base, sampleWidth, sampleHeight, fRowBytes);\n\t}\n\tthorPresentStage(ThorPresentPhase::Finish);')
(p/'MiniIOMobileFramebuffer.cpp').write_text(new)
(p/'thor-scanout-backing.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path)))
rec=next((b/'build/xnu/ios-obj').glob('DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json')).read_text().strip().removesuffix(',')
r=json.loads(rec)
cmd=r['arguments'].copy();cmd[cmd.index(str(src))]=str(p/'MiniIOMobileFramebuffer.cpp');cmd[cmd.index('-o')+1]=str(p/'MiniIOMobileFramebuffer.cpo')
cmd += ['-iquote',str(src.parent)]
for key,ext in [('-MF','d'),('-MJ','json')]:
 if key in cmd: cmd[cmd.index(key)+1]=str(p/('compile.'+ext))
with (p/'compile.log').open('w') as f: rc=subprocess.run(cmd,cwd=r['directory'],stdout=f,stderr=f).returncode
(p/'compile.status').write_text(str(rc)+'\n')
if rc: raise SystemExit(rc)
