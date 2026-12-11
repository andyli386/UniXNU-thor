from pathlib import Path
import hashlib,json,re,shutil,subprocess
out=Path(__file__).resolve().parents[1]
base=out.parent/'v206-optimized'
hardware=out.parent/'v206-metal-analysis'
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert (out/'prepare/clone.status').read_text().strip()=='0'
assert H(out/'prepare/0001-sample-photos-top-band.patch')=='8fdeedee214b557d50419b75ba13614d9f87a995c97c11eb37c29b6677048b6c'
sha='06fa2108f2196e9aea9fb6be1d5c5cbb0635e85b9f7a21fd0a3df8998d27b75d'
assert (hardware/'test.status').read_text().strip()=='0'
rt=out/'runtime'; bridge='PongMetalBridge.dylib'
receipt=json.loads((base/'runtime/final-inputs.json').read_bytes())
rec=json.loads((hardware/'runtime/final-inputs.json').read_bytes())['payloads'][bridge]
assert H(hardware/'runtime'/bridge)==rec['sha256']==sha
subprocess.run(['codesign','--verify','--strict',hardware/'runtime'/bridge],check=True)
for name,item in receipt['payloads'].items():
 assert H(rt/name)==item['sha256'],name
shutil.copy2(hardware/'runtime'/bridge,rt/bridge)
newdir='/private/var/thor-metal-pool-v207-'+sha[:16]
hdr=(rt/'thor_metal_pool_payload.h').read_text().replace(Path(receipt['pool_path']).name,Path(newdir).name)
hdr,n=re.subn(r'(?m)^#define THOR_METAL_POOL_PAYLOAD_BYTES [0-9]+u$',f'#define THOR_METAL_POOL_PAYLOAD_BYTES {rec["bytes"]}u',hdr);assert n==1
for p in [rt/'thor_metal_pool_payload.h',out/'build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h']:
 assert str(rt) in hdr and hdr.count(Path(newdir).name)==1
 p.write_text(hdr)
receipt['pool_path']=newdir;receipt['payloads'][bridge]=rec
(rt/'final-inputs.json').write_text(json.dumps(receipt,indent=2)+'\n')
tree=out/'build-tree/.cache/xnu-work'
units=['iokit/Kernel/MiniIOMobileFramebuffer.cpp','osfmk/kern/task_policy.c']
transforms={n:{'baseline':H(tree/n)} for n in units}
assert all(H(tree/n)==H(base/'build-tree/.cache/xnu-work'/n) for n in units)
subprocess.run(['patch','-p1','-i',str(out/'prepare/0001-sample-photos-top-band.patch')],cwd=tree,check=True)
for n in units:transforms[n]['candidate']=H(tree/n)
for n in ['bsd/kern/kern_exec.c', 'iokit/Kernel/MiniIOSurface.cpp']:
 assert H(tree/n)==H(base/'build-tree/.cache/xnu-work'/n)
(out/'source.json').write_text(json.dumps(dict(baseline=base.name,units=transforms,bridge_patch=H(out/'prepare/0001-break-cross-queue-completion-cycles.patch'),photo_patch=H(out/'prepare/0001-sample-photos-top-band.patch'),bridge=rec,pool=newdir),indent=2)+'\n')
