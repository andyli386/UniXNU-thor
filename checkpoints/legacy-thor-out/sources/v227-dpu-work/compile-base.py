from pathlib import Path
import difflib, json, subprocess
work = Path(__file__).resolve().parent
build = work.parent / 'v226-unified/build-tree'
rel = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
src = build / '.cache/xnu-work' / rel
db = next((build/'build/xnu/ios-obj').glob('DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'))
r=json.loads(db.read_text().strip().removesuffix(','))
cmd=r['arguments'].copy()
idx=next(i for i,arg in enumerate(cmd) if arg.endswith('/'+rel))
cmd[idx]=str(src)
cmd[cmd.index('-o')+1]=str(work/'base.cpo')
cmd+=['-iquote',str(src.parent)]
for key,ext in [('-MF','d'),('-MJ','json')]:
    if key in cmd: cmd[cmd.index(key)+1]=str(work/('basecompile.'+ext))
with (work/'basecompile.log').open('w') as log:
    rcode=subprocess.run(cmd,cwd=r['directory'],stdout=log,stderr=log).returncode
(work/'basecompile.status').write_text(str(rcode)+'\n')
raise SystemExit(rcode)
