"""Verify complete Rust package, runtime, FFI bridge, fixed compiler and shader sources."""
from pathlib import Path
import json,hashlib,os,subprocess
p=Path(__file__).resolve().parent;b=p.parent/'v221-cadence-work'
def sha(f):
    with Path(f).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def scan(root,subdirs):
    identity={}
    for sub in subdirs:
        for folder,dirs,files in os.walk(root/sub):
            dirs[:]=sorted(d for d in dirs if d not in ['target','.git','__pycache__'])
            for name in files:
                f=Path(folder)/name
                identity[str(f.relative_to(root))]=sha(f)
    return identity
def stamp(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
dirs=['translator','pong-metal-input','rust-package']
a,z=scan(b,dirs),scan(p,dirs);assert a.keys()==z.keys()
changes={k:{'before':v,'after':z[k]} for k,v in a.items() if z[k]!=v}
assert changes==json.loads((p/'selection.json').read_bytes())
base=json.loads((p.parent/'v221-unified/prepare/evidence/combined-rust-inputs.json').read_bytes())
assert base['candidate_snapshot']==stamp(a)
assert sha(b/'scanout-convert-v187-original.air')==sha(p/'scanout-convert-v187-original.air')==base['shader_sha256']
assert sha(b/'build-final.py')==sha(p/'build-final.py')
side=base['cargo_absolute_dependency'];sidepath=Path(side['path']);top=sidepath.parent.parent.parent
absid=scan(top,[sidepath.relative_to(top)]);assert len(absid)==side['files'] and stamp(absid)==side['source_digest']
data=dict(file_count=len(a),baseline=stamp(a),candidate=stamp(z),changes=changes,patch_sha256=sha(p/'0001-replenish-after-resource-creation.patch'),cargo_build_script=sha(p/'build-final.py'),rustc=subprocess.check_output(['/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc','-Vv'],text=True).strip(),shader_sha256=base['shader_sha256'],absolute_dependency=side)
(p/'checked-sources.json').write_text(json.dumps(data,indent=2)+'\n')
print('PASS source parity files=',len(a),'fixed=',len(absid),'deltas=',len(changes),'archive base=',base['candidate_snapshot'])
