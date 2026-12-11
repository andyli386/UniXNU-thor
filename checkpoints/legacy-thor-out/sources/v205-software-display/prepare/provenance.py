import hashlib,json
from pathlib import Path
import subprocess
out=Path(__file__).resolve().parents[1];parent=out.parent/'v204-freeze-repair-final'
root=out/'build-tree/.cache/xnu-work';old=parent/'build-tree/.cache/xnu-work'
hash_file=lambda p:hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
manifest=json.loads((out/'policy-sources.json').read_bytes())
for n,r in manifest.items():
    if n.endswith('/kern_exec.c'):
        candidate=(out/n).read_text().replace('thor-console-v205','thor-console-v204').replace('THOR CONSOLE V205','THOR CONSOLE V204')
        assert hashlib.sha256(candidate.encode()).hexdigest()==r['sha256']
    else:assert hash_file(out/n)==r['sha256'],n
    assert hash_file(parent/n)==r['parent_sha256'],n
kernel_units=('bsd/kern/kern_exec.c','bsd/kern/thor_console_v172_payload.h','bsd/kern/ThorSoftwareDisplayPolicy.h','osfmk/kern/task_policy.c')
applied=out/'0001-observe-app-coalition-role.patch'
assert hash_file(applied)=='e1be28ad9ca2e567eb944bcac2b22ab9a287eca8ca3c4b04f1c2f66552b23b78'
checked=subprocess.run(['git','apply','--reverse','--check',str(applied)],cwd=root)
assert checked.returncode==0
for n in ('drivers/NativeUfs/PongUfsTransport.cpp','drivers/PongPower/PongPlatformResources.cpp','drivers/PongPower/ThorActiveTcs.h'):
    assert hash_file(out/'device'/n)==hash_file(parent/'device'/n),n
staged=json.loads((out/'runtime/final-inputs.json').read_bytes())
console=out.parent/'v205-app-telemetry/libpong-console-v205.dylib'
assert hash_file(console)==staged['payloads'][console.name]['sha256']
print(json.dumps(dict(source={n:{'parent':hash_file(old/n),'candidate':hash_file(root/n)} for n in kernel_units},
    delta_patches={p.name:hash_file(p) for p in sorted(out.glob('*.patch'))},runtime_sha256=hash_file(console),
    runtime_uuid=staged['payloads'][console.name]['uuid'],driver_policy=manifest),indent=2))
