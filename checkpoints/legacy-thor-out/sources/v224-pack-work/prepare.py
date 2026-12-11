from pathlib import Path
import hashlib,shutil,json,re
out=Path(__file__).resolve().parents[1]
w=out/'v224-pack-work'; oldw=out/'v223-pack-work';base=out/'v223-unified';root=out/'v224-unified';prep=root/'prepare'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
par=json.loads((base/'unified-verification.json').read_bytes())
assert sha(base/par['image'])==par['image_sha256']=='def971ec6bf88bbf9eb27f949de9dd9951bbd82306a4f893ce1d8084c5d58ea2'
assert sha(base/'prepare/source-lock.json')==par['source_lock_sha256']
prep.mkdir(parents=True);(prep/'evidence').mkdir()
def bump(s):
    return re.sub(r'v22[23]|\b22[23]\b',lambda m:{'222':'223','223':'224','v222':'v223','v223':'v224'}[m[0]],s).replace('2831a835b92d311f68ff368a4d8cc1f3f45844c0ef1f2aa3e479b67a350ac565',par['image_sha256'])
def cp(a,b):
    b.write_text(bump(a.read_text()));shutil.copymode(a,b)
for n in ('build.sh','clone.sh','package.sh','rebuild.sh','stage-collector.py','stage-path.py','stage-settings.py','relocate.py','audit-driver-objects.py','record-source.py'):
    cp(base/'prepare'/n,prep/n)
for n in ('apply-approved.py','independent.py','start.sh','prepare-host.py'):cp(oldw/n,w/n)
history=out/'v224-history-work';history.mkdir()
for n in ('history.py','check.py','report.py','capture-history.sh','prepare.py'):
    a=out/'v223-history-work'/n;b=history/n;b.write_text(a.read_text().replace('v223','v224').replace('000000000223','000000000224'));shutil.copymode(a,b)
def edit(f,old,new):
    s=f.read_text();assert s.count(old)==1,(f,old);f.write_text(s.replace(old,new))
host=w/'prepare-host.py'
edit(host,"old='and boot not in latest[\"corroborated_v221\"] and boot not in v223[\"corroborated_v223\"]):'","old='and boot not in v223[\"corroborated_v223\"]):'")
cp(base/'prepare/01-collector-directory.patch',w/'collector.patch')
cp(base/'package-v223.py',root/'package-v224.py')
edit(prep/'stage-settings.py',";entry=scope['settings']","\nentry=scope.get('settings')\nif entry is None:raise SystemExit(0)")
edit(prep/'record-source.py','files.add(Path("runtime") / scope["settings"]["name"])','files.add(Path("runtime/libpong-settings-v185.dylib"))')
f=root/'package-v224.py'
s=f.read_text()
a=s.index('    settings = scope["settings"]');b=s.index('    manifest["config_change"]["bootargs_changed"]',a)
s=s[:a]+'''    name = "libpong-settings-v185.dylib"
    settings = scope.get("settings")
    current = runtime["payloads"][name]
    assert manifest["ui_stage_tag"] == (base / "runtime/ui-tag.txt").read_text().strip() == (root / "runtime/ui-tag.txt").read_text().strip()
    assert manifest["ui_sha256"] == parent["runtime"]["libpong-ui.dylib"]["sha256"] == runtime["payloads"]["libpong-ui.dylib"]["sha256"]
    for field in ("sha256", "uuid"):
        assert manifest["settings_"+field] == parent["runtime"][name][field]
    if settings:
        assert current == {field: settings[field] for field in ("sha256", "bytes", "uuid")}
        assert current["sha256"] != parent["runtime"][name]["sha256"]
        assert settings["stage_path"] != manifest["settings_stage_path"]
        for field in ("sha256", "uuid", "stage_path"):
            manifest["settings_"+field]=settings[field]
    else:
        assert all(parent["runtime"][name][k]==v for k,v in current.items())
'''+s[b:]
a=s.index('    assert scope.get("metal") and not scope.get("collector")');b=s.index('    if scope.get("metal"):',a)
s=s[:a]+'''    changed_names = {scope[k]["name"] for k in ("metal", "settings", "collector") if scope.get(k)}
    assert man["settings_stage_path"].encode() + bytes(1) in payload
    for field in ("sha256", "uuid"):
        assert man["settings_" + field] == runtime["payloads"]["libpong-settings-v185.dylib"][field]
    if scope.get("settings"):
        assert man["settings_stage_path"] == scope["settings"]["stage_path"]
'''+s[b:]
f.write_text(s.replace('bridge_version = "v224" if metal else "v221"','bridge_version = "v224" if metal else "v223"'))
scope=dict(release=root.name,parent_sha256=par['image_sha256'],changes=[],patches=[],added_selectors={},kernel_new_strings=[],changed_objects=[],independent_driver_objects={},evidence={})
(prep/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
