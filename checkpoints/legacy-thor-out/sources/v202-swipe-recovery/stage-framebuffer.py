"""Replay two independently reviewed v201 diffs and produce one V202 source file."""
import argparse
import difflib
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

out=Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument('retirement_sha')
p.add_argument('observation_sha')
args=p.parse_args()
rel=Path('iokit/Kernel/MiniIOMobileFramebuffer.cpp')
base=out.parent/'v201-desktop-freeze/used-object-tree/.cache/xnu-work'/rel
work=out/'build-tree/.cache/xnu-work'/rel
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
if sha(base)!='98bfa56f0e8adf797c4a654e198f98ff6485c45f1fdd316e29ae37200bcd56d1':
    raise SystemExit('unexpected v201 framebuffer source')
inputs=[(out.parent/'v202-retired-swaps/0001-remember-observed-swap-retirements.patch',args.retirement_sha),
        (out.parent/'v202-present-observer/0001-observe-native-presenter-independently.patch',args.observation_sha)]
with tempfile.TemporaryDirectory(prefix='.framebuffer-',dir=out) as td:
    temp=Path(td)
    stages=[]
    for i,(patch,expected) in enumerate(inputs):
        if sha(patch)!=expected:
            raise SystemExit('unexpected patch '+str(patch))
        path=temp/str(i)/rel
        path.parent.mkdir(parents=True)
        shutil.copy2(base,path)
        subprocess.run(['git','apply','--check',str(patch)],cwd=temp/str(i),check=True)
        subprocess.run(['git','apply',str(patch)],cwd=temp/str(i),check=True)
        stages.append(path)
        shutil.copyfile(patch,out/patch.name)
    merged=subprocess.check_output(['git','merge-file','-p',str(stages[0]),str(base),str(stages[1])])
    if b'THOR SWAP HISTORY: requested=' not in merged or b'fThorObserveFrames' not in merged:
        raise SystemExit('merged file missing approved function')
    work.write_bytes(merged)
    delta=difflib.unified_diff(base.read_text().splitlines(True),merged.decode().splitlines(True),
            fromfile='a/'+str(rel),tofile='b/'+str(rel))
    (out/'combined-framebuffer.patch').write_text(''.join(delta))
    record={'base_sha256':sha(base),'patches':{x.name:h for x,h in inputs},'merged_sha256':sha(work),
            'merged_diff_sha256':sha(out/'combined-framebuffer.patch')}
    (out/'framebuffer-inputs.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record))
