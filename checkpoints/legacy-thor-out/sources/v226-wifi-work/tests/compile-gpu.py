import json,os,subprocess,hashlib
from pathlib import Path
work=Path(__file__).resolve().parents[1]
base=work.parent/'v225-unified'
env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
d=base/'build-tree/build/pong-adreno'
r=json.loads((d/'build-report.json').read_text())
cmd,=[c for c in r['commands'] if any(x.endswith('/PongAdrenoPlatform.cpp') for x in c)]
assert cmd[-2]=='-o'
orig=(d/'PongAdrenoPlatform.o').read_bytes()
for label,tree in [('base',base),('candidate',work)]:
    new=[x.replace(str(base/'device/drivers/PongAdreno'),str(tree/'device/drivers/PongAdreno')) for x in cmd[:-2]]
    dest=work/('build/PongAdrenoPlatform-'+label+'.o')
    p=subprocess.run([*new,'-o',str(dest)],env=env,capture_output=True)
    (work/('build/gpu-'+label+'.log')).write_bytes(p.stderr)
    assert not p.returncode,p.stderr
    assert (dest.read_bytes()==orig)==(label=='base')
    names=subprocess.check_output(['xcrun','nm','-u',str(dest)],env=env,text=True)
    assert ('_pong_thor_gpu_gcc_vote' in names)==(label=='candidate')
    print(label,hashlib.sha256(dest.read_bytes()).hexdigest())
