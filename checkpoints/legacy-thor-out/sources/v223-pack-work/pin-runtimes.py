from pathlib import Path
p=Path(__file__).resolve().parent.parent/'v223-unified';pkg=p/'package-v223.py'
t=pkg.read_text()
a=t.index('    for key in ("settings", "ui"):');b=t.index('    manifest["config_change"]["bootargs_changed"]',a)
t=t[:a]+'''    settings = scope["settings"]
    name = settings["name"]
    current = runtime["payloads"][name]
    assert current == {field: settings[field] for field in ("sha256", "bytes", "uuid")}
    assert current["sha256"] != parent["runtime"][name]["sha256"]
    assert manifest["ui_stage_tag"] == (base / "runtime/ui-tag.txt").read_text().strip() == (root / "runtime/ui-tag.txt").read_text().strip()
    assert manifest["ui_sha256"] == parent["runtime"]["libpong-ui.dylib"]["sha256"] == runtime["payloads"]["libpong-ui.dylib"]["sha256"]
    for field in ("sha256", "uuid", "stage_path"):
        manifest["settings_" + field] = settings[field]
'''+t[b:]
a=t.index('    changed_names = {scope[k]');b=t.index('    if scope.get("metal"):',a)
t=t[:a]+'''    assert scope.get("metal") and not scope.get("collector") and not scope.get("added_selectors")
    changed_names = {scope[k]["name"] for k in ("metal", "settings")}
    assert changed_names == {"PongMetalBridge.dylib", "libpong-settings-v185.dylib"}
    settings = scope["settings"]
    assert settings["stage_path"].encode() + bytes(1) in payload
    for field in ("sha256", "uuid", "stage_path"):
        assert man["settings_" + field] == settings[field]
'''+t[b:]
pkg.write_text(t)
x=p/'prepare/record-source.py';t=x.read_text();a=t.index('for key in ("ui", "settings"):');b=t.index('for name, expected in as_json',a)
t=t[:a]+'''subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-settings.py"), "verify"], check=True)
files.update(file.relative_to(root) for file in (prepare / "settings").rglob("*") if file.is_file())
files.add(Path("runtime") / scope["settings"]["name"])
files.add(Path("build-tree/.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h"))
files.add(Path("runtime/ui-tag.txt"))
'''+t[b:];x.write_text(t)
x=p/'prepare/rebuild.sh';s=x.read_text().replace('for platform in ui settings; do python3.13 -IB prepare/stage-app-runtime.py "$platform" stage; done','python3.13 -IB prepare/stage-settings.py stage');x.write_text(s)
q=p/'prepare/stage-app-runtime.py';t=q.read_text().replace("q.add_argument('name',choices=['ui','settings']);","").replace("scope.get(a.name)","scope['settings']").replace("if not entry:raise SystemExit(0)\n","").replace("{'ui':'libpong-ui.dylib','settings':'libpong-settings-v185.dylib'}[a.name]","'libpong-settings-v185.dylib'").replace('p/a.name/','p/"settings"/').replace("{'ui':'THOR_UI_RUNTIME_STAGE_PATH','settings':'THOR_SETTINGS_V180_STAGE_PATH'}[a.name]","'THOR_SETTINGS_V180_STAGE_PATH'").replace("    if a.name=='ui': (r/'runtime/ui-tag.txt').write_text(entry['tag']+'\\n')\n","").replace("{'ui':'thor_ui_runtime_payload','settings':'thor_settings_v180_payload'}[a.name]","'thor_settings_v180_payload'")
a=t.index("if a.name=='ui':");b=t.index("assert meta['payloads']",a)
t=t[:a]+t[b:];assert 'a.name' not in t;p.joinpath('prepare/stage-settings.py').write_text(t);q.unlink()
