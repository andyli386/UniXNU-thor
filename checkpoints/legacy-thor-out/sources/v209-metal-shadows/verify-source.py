from pathlib import Path
import hashlib,json,subprocess
root=Path(__file__).resolve().parent
old=root.parent/'v194-gpu-cellular-candidate/runtime-build/rust-recovery'
project=Path('translator/crates/metal2vulkan-runtime/src/render/shadows.rs')
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def sources(p):
    files=[]
    for sub in ('translator','pong-metal-input','rust-package'):
        for f in (p/sub).rglob('*'):
            rel=f.relative_to(p)
            if any(x in ['target','.git'] for x in rel.parts) or not f.is_file():continue
            files.append(str(rel))
    return sorted(files)
files=sources(old);assert files==sources(root)
changes={}
for name in files:
    a=old/name;b=root/name
    if a.stat().st_size==b.stat().st_size and a.read_bytes()==b.read_bytes():continue
    changes[name]={'v207_rust_source':sha(a),'v209_rust_source':sha(b)}
assert list(changes)==[str(project)],list(changes)
delta=root/'0001-index-pass-shadow-identities.patch'
subprocess.run(['git','apply','--check',str(delta)],cwd=old/'translator',check=True)
subprocess.run(['git','apply','--reverse','--check',str(delta)],cwd=root/'translator',check=True)
print(json.dumps({'baseline':str(old),'compared_files':len(files),'comparison_scope':'All files in translator, pong-metal-input and rust-package, excluding only .git and target directories','changed':changes,'patch_sha256':sha(delta),'scanout_equals_recovered_original':sha(root/'scanout-convert-v187-original.air')=='69ec74bc70f9e63a66e84f61be3e0c012eccf6d5e65a137aeb94491e4096db54','patch_applies_and_reverses':True},indent=2))
