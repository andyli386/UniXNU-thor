from pathlib import Path
import hashlib,json,shutil,os,re
out = Path(__file__).resolve().parent.parent
base=out/'v221-unified'
root=out/'v222-unified'
prep=root/'prepare'
prep.mkdir(parents=True, exist_ok=False)
(prep/'evidence').mkdir()
parent=json.loads((base/'unified-verification.json').read_bytes())
assert parent['image_sha256']=='66d09880a2b72867c989442a1d2b6766773812453dd3b4523c8e7d86df43819c'
assert hashlib.sha256((base/'prepare/source-lock.json').read_bytes()).hexdigest()==parent['source_lock_sha256']
def bump(text):
    return re.sub(r'\b220\b|\b221\b|v220|v221',lambda m:{'220':'221','221':'222','v220':'v221','v221':'v222'}[m[0]],text).replace('5712df1e9c5810d6dffa0c8da4c2ce941f81803e0138c1c0255106de0dafcfd2',parent['image_sha256'])
def copy_bump(file,to):
    text=bump(file.read_text())
    to.write_text(text)
    shutil.copymode(file,to)
for name in ['build.sh','clone.sh','package.sh','rebuild.sh','stage-collector.py','stage-path.py','relocate.py','audit-driver-objects.py','record-source.py']:
    copy_bump(base/'prepare'/name,prep/name)
copy_bump(out/'v221-pack-work/apply-approved.py',out/'v222-pack-work/apply-approved.py')
copy_bump(base/'package-v221.py',root/'package-v222.py')
package=root/'package-v222.py'
s=package.read_text().replace('"thor-qrtr-rx-followup")','"thor-qrtr-rx-followup", "thor-qrtr-service-window")')
s=s.replace('Stage the signed v221 diagnostics','Stage the signed v220 diagnostics').replace('else "v214"','else "v221"').replace('diagnostic_version = "v222" if collector else "v221"','diagnostic_version = "v222" if collector else "v220"')
package.write_text(s)
scope={'release':root.name,'parent_sha256':parent['image_sha256'],'changes':[],'patches':[],'added_selectors':{},'kernel_new_strings':[],'changed_objects':[],'independent_driver_objects':{},'evidence':{}}
(prep/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
