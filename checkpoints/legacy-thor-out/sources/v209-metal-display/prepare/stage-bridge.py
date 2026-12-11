"""Bind the reviewed, signed bridge and v208 focus collector to this v207 hardware parent."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

root=Path(__file__).resolve().parents[1]
parent=root.parent/'v207-metal-display'
origin=Path(sys.argv[1]).resolve()
digest,uid=sys.argv[2:4]
patch=Path(sys.argv[4]).resolve()
patch_sha=sys.argv[5]
evidence_paths=list(map(Path,sys.argv[6:]))
assert evidence_paths and all(p.is_file() and p.stat().st_size for p in evidence_paths)
abi=runpy.run_path(str(root.parent/'v200-turnip-ab-candidate/package-v200.py'))['MACHO']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
receipt=json.loads((root/'runtime/final-inputs.json').read_bytes())
prior=json.loads((parent/'runtime/final-inputs.json').read_bytes())
name='PongMetalBridge.dylib';diag='libpong-console-v205.dylib'
assert (root/'prepare/staging.status').read_text().strip()=='0'
assert sha(origin)==digest and abi(origin.read_bytes())['uuid']==uid
assert sha(patch)==patch_sha and 'crates/metal2vulkan-runtime/src/render/shadows.rs' in patch.read_text()
assert prior['payloads'][name]['uuid']!=uid and prior['payloads'][name]['sha256']!=digest
assert prior['payloads'][name]==receipt['payloads'][name] and all(
    prior['payloads'][n]==v for n,v in receipt['payloads'].items() if n!=diag)
base=abi((parent/'runtime'/name).read_bytes());candidate=abi(origin.read_bytes())
assert candidate['install_name']==base['install_name']
subprocess.run(['codesign','--verify','--strict',str(origin)],check=True)
assert sha(root/'runtime'/diag)==receipt['payloads'][diag]['sha256']=='371d7cf72c914f094e5b0cf31ea03d185264aad6c7eeba6c898a347f53644f5a'
assert receipt['diagnostic_stage_path']=='/private/var/thor-console-v208/'+diag
newpool='/private/var/thor-metal-pool-v209-'+digest[:16]
rt=root/'runtime'
hdr=rt/'thor_metal_pool_payload.h'
s=hdr.read_text();old=Path(prior['pool_path']).name
assert s.count(old)==1 and str(rt/name) in s
s=s.replace(old,Path(newpool).name)
s,n=re.subn(r'(?m)^#define THOR_METAL_POOL_PAYLOAD_BYTES [0-9]+u$',f'#define THOR_METAL_POOL_PAYLOAD_BYTES {origin.stat().st_size}u',s)
assert n==1
for f in [hdr,root/'build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h']:f.write_text(s)
shutil.copy2(origin,rt/name)
shutil.copy2(patch,root/'prepare'/patch.name)
receipt['payloads'][name]={'sha256':digest,'bytes':origin.stat().st_size,'uuid':uid}
receipt['pool_path']=newpool
(rt/'final-inputs.json').write_text(json.dumps(receipt,indent=2)+'\n')
evidence={}
for f in evidence_paths:
    dest=root/'prepare'/('bridge-'+f.name)
    assert not dest.exists()
    shutil.copy2(f,dest)
    evidence[dest.name]=sha(dest)
meta=dict(parent=parent.name,parent_image_sha256='9ccd37db92bdc3b8751afe3ba4a095fdbae1e88ec95661d7d0bc643c5a897266',
          source_date_epoch=int(origin.stat().st_mtime),patch={patch.name:patch_sha},bridge=receipt['payloads'][name],pool=newpool,collector=receipt['payloads'][diag],
          collector_path=receipt['diagnostic_stage_path'],bridge_source=str(origin),evidence=evidence,
          changes=['Deduplicate repeated Metal pass shadow identities in original first-seen order.',
                   'Stage the v208 signed focus collector for bounded SpringBoard/backboardd follow-up stacks.'])
(root/'source.json').write_text(json.dumps(meta,indent=2)+'\n')
