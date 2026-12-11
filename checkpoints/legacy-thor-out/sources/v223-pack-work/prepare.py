from pathlib import Path
import json,hashlib,shutil,re
o=Path(__file__).resolve().parents[1];w=o/'v223-pack-work';base=o/'v222-unified';r=o/'v223-unified';p=r/'prepare'
p.mkdir(parents=True);(p/'evidence').mkdir()
par=json.loads((base/'unified-verification.json').read_bytes())
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
assert sha(base/par['image'])==par['image_sha256']=='2831a835b92d311f68ff368a4d8cc1f3f45844c0ef1f2aa3e479b67a350ac565'
assert sha(base/'prepare/source-lock.json')==par['source_lock_sha256']
def bump(s):
    t=re.sub(r'v22[12]|\b22[12]\b',lambda m:{'v221':'v222','v222':'v223','221':'222','222':'223'}[m[0]],s)
    return t.replace('66d09880a2b72867c989442a1d2b6766773812453dd3b4523c8e7d86df43819c',par['image_sha256'])
def transfer(src,dst):
    dst.write_text(bump(src.read_text()));shutil.copymode(src,dst)
for name in ['build.sh','clone.sh','package.sh','rebuild.sh','stage-collector.py','stage-path.py','relocate.py','audit-driver-objects.py','record-source.py']:
    transfer(base/'prepare'/name,p/name)
for n in ['apply-approved.py','independent.py','build-metal.py']:
    transfer(o/'v222-pack-work'/n,w/n)
pkg=r/'package-v223.py';transfer(base/'package-v222.py',pkg)
t=pkg.read_text().replace('"thor-qrtr-service-window")','"thor-qrtr-service-window", "thor-qrtr-ssctl-fields")').replace('bridge_version = "v223" if metal else "v222"', 'bridge_version = "v223" if metal else "v221"')
pkg.write_text(t)
scope=dict(release=r.name,parent_sha256=par['image_sha256'],changes=[],patches=[],added_selectors={},kernel_new_strings=[],changed_objects=[],independent_driver_objects={},evidence={})
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
(w/'collector.patch').write_text(bump((base/'prepare/01-collector-directory.patch').read_text()))
for name in ('history.py','check.py','report.py','capture-history.sh','prepare.py'):
    src=o/'v222-history-work'/name;dest=o/'v223-history-work'/name;dest.parent.mkdir(exist_ok=True)
    dest.write_text(src.read_text().replace('v222','v223').replace('000000000220','000000000223'));shutil.copymode(src,dest)
