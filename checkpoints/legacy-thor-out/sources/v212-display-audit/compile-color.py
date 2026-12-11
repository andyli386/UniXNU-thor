import json,subprocess
from pathlib import Path
p=Path(__file__).resolve().parent
d=p.parent/'v211-cpu-demand/build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'
j=json.JSONDecoder().raw_decode(d.read_text())[0]
src=Path(j['file'])
baseline=src.read_text(); old=(p/'color-original.inc').read_text(); new=(p/'color-candidate.inc').read_text()
assert baseline.count(old)==1
candidate=p/'patched.cpp'; candidate.write_text(baseline.replace(old,new))
args=j['arguments'][:]
args[args.index(str(src))]=str(candidate)
args += ['-iquote',str(src.parent)]
for option, target in [('-o','patched.cpo'),('-MF','patched.cpd'),('-MJ','patched.cpo.json'),('-MT','patched.cpo')]:
 if option in args:args[args.index(option)+1]=str(p/target)
subprocess.run(args,cwd=j['directory'],check=True)
