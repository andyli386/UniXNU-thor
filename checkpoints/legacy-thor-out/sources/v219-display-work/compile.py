from pathlib import Path
import hashlib,json,subprocess
p=Path(__file__).resolve().parent
parent=p.parent/'v218-unified'
build=parent/'build-tree/build/pong-adreno'
commands=json.loads((build/'build-report.json').read_bytes())['commands']
cmds=[c for c in commands if any(x.endswith('/ArmSmmu4KLive.c') for x in c)]
assert len(cmds)==1
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
for impl in ['base','candidate']:
 cmd=cmds[0].copy()
 i=next(i for i,s in enumerate(cmd) if s.endswith('/ArmSmmu4KLive.c'))
 cmd[i]=str(p/impl/'ArmSmmu4KLive.c')
 target=p/'build'/('kernel-'+impl+'.o')
 cmd[cmd.index('-o')+1]=str(target)
 subprocess.run(cmd,check=True)
 if impl=='base':assert target.read_bytes()==(build/'ArmSmmu4KLive.o').read_bytes()
 print(impl,sha(target),flush=True)
