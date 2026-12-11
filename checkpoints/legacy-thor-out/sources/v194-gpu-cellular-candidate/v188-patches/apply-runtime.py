"""Verify v188 signed runtime inputs and stage the .incbin header after XNU overlays."""
from pathlib import Path
import hashlib, json, shutil, sys
stg=Path(__file__).resolve().parent
out=stg.parent
manifest=json.loads((stg/'runtime.json').read_text())
root=Path(sys.argv[1]).resolve(strict=True)
if root!=out/'build-tree': raise SystemExit('Expected isolated v188 build tree')
for name,record in manifest['payloads'].items():
    path=out/'runtime'/name
    if path.resolve(strict=True)!=path or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256'] or path.stat().st_size!=record['bytes']:
        raise SystemExit('Runtime input changed: '+str(path))
header=out/'runtime/thor_metal_pool_payload.h'
if hashlib.sha256(header.read_bytes()).hexdigest()!=manifest['header_sha256']:
    raise SystemExit('Unexpected runtime payload header')
target=root/'.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h'
changed=not target.exists() or target.read_bytes()!=header.read_bytes()
if changed: shutil.copyfile(header,target)
# .incbin dependencies are not automatic in the inherited Makefiles.
# Always force the object that embeds both new signed libraries to compile.
for suffix in ('o','o.json'):
    (root/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT'/('kern_exec.'+suffix)).unlink(missing_ok=True)
print('Verified v188 runtime identities and staged independent payload header; kern_exec rebuild required')
