"""Extend the release recipe to stage and independently audit its selected UI and Settings libraries."""
from pathlib import Path
import shutil
w=Path(__file__).resolve().parent;r=w.parent/'v223-unified';p=r/'prepare'
pkg=r/'package-v223.py';t=pkg.read_text()
# Scope entries carry the actual signed identity and boot-specific staging path.
needle='    manifest["config_change"]["bootargs_changed"] = bool(replacements)'
add='''    for key in ("settings", "ui"):
        entry = scope.get(key)
        if not entry:
            continue
        name = entry["name"]
        current = runtime["payloads"][name]
        assert current == {field: entry[field] for field in ("sha256", "bytes", "uuid")}
        assert current["sha256"] != parent["runtime"][name]["sha256"]
        if key == "ui":
            assert manifest["ui_sha256"] == parent["runtime"][name]["sha256"]
            assert manifest["ui_stage_tag"] == (base / "runtime/ui-tag.txt").read_text().strip()
            manifest["ui_stage_tag"] = (root / "runtime/ui-tag.txt").read_text().strip()
            assert entry["stage_path"] == "/private/var/pong/libpong-ui-" + manifest["ui_stage_tag"] + ".dylib"
        manifest[key + "_sha256"] = current["sha256"]
        manifest[key + "_uuid"] = current["uuid"]
        manifest[key + "_stage_path"] = entry["stage_path"]
'''
assert t.count(needle)==1;t=t.replace(needle,add+needle)
old='changed_names = {scope[k]["name"] for k in ("collector", "metal") if scope.get(k)}'
new='''changed_names = {scope[k]["name"] for k in ("collector", "metal", "ui", "settings") if scope.get(k)}
    for key in ("ui", "settings"):
        if entry := scope.get(key):
            assert entry["stage_path"].encode() + bytes(1) in payload
            for suffix, value in (("stage_path", entry["stage_path"]), ("sha256", entry["sha256"]), ("uuid", entry["uuid"])):
                assert man[key + "_" + suffix] == value'''
assert t.count(old)==1;t=t.replace(old,new);pkg.write_text(t)
q=p/'record-source.py';t=q.read_text();needle='for name, expected in as_json(prepare / "evidence/recovery-host-inputs.json").items():'
new='''for key in ("ui", "settings"):
    if scope.get(key):
        subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-app-runtime.py"), key, "verify"], check=True)
        files.update(file.relative_to(root) for file in (prepare/key).rglob("*") if file.is_file())
        files.add(Path("runtime") / scope[key]["name"])
        files.add(Path("build-tree/.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h"))
        files.add(Path("runtime/ui-tag.txt"))
'''
assert t.count(needle)==1;t=t.replace(needle,new+needle);q.write_text(t)
q=p/'rebuild.sh';t=q.read_text();needle='bash prepare/build.sh';assert t.count(needle)==1
q.write_text(t.replace(needle,'for platform in ui settings; do python3.13 -IB prepare/stage-app-runtime.py "$platform" stage; done\n'+needle))
q=p/'stage-app-runtime.py';shutil.copy2(w/q.name,q)
