"""Replay accepted patches from pinned v226 files, then audit object and archive selection."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
base = root.parent / "v226-unified"
prepare = root / "prepare"


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def as_json(file):
    return json.loads(file.read_bytes())


scope = as_json(prepare / "scope.json")
assert scope["parent_sha256"] == "d2c138222f322ca29bc0c8a3e5754d37bad37a08983a023d4cb41ad0935bbd92" and scope["release"] == "v227-unified"
old = as_json(base / "prepare/source-lock.json")
parent = as_json(base / "unified-verification.json")
assert parent["image_sha256"] == "d2c138222f322ca29bc0c8a3e5754d37bad37a08983a023d4cb41ad0935bbd92"
assert parent["source_lock_sha256"] == digest(base / "prepare/source-lock.json")
assert (prepare / "build.status").read_text().strip() == "0"
for name, expected in scope["evidence"].items():
    assert digest(prepare / "evidence" / name) == expected, name
assert as_json(prepare / "evidence/v226-reverified.json") == parent

inputs = {}
outputs = set()
with tempfile.TemporaryDirectory() as folder:
    replay = Path(folder)
    for patch in scope["patches"]:
        file = prepare / patch["file"]
        assert digest(file) == patch["sha256"], file
        directory = Path(patch["directory"])
        added, removed = [], []
        for line in file.read_text().splitlines():
            for heading, result in (("+++ b/", added), ("--- a/", removed)):
                if line.startswith(heading):
                    result.append(directory / line[len(heading):].split("\t")[0])
        assert added and set(removed).issubset(added), file
        for relative in added:
            assert not relative.is_absolute() and ".." not in relative.parts
            dest = replay / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            if relative not in outputs and (base / relative).exists():
                inputs[str(relative)] = digest(base / relative)
                if str(relative) in old["files"]:
                    assert inputs[str(relative)] == old["files"][str(relative)], relative
                shutil.copyfile(base / relative, dest)
            outputs.add(relative)
        subprocess.run(["patch", "--batch", "--fuzz=0", "-s", "-p1", "-i", str(file)], cwd=replay / directory, check=True)
    for relative in outputs:
        assert digest(replay / relative) == digest(root / relative), relative

audit = as_json(prepare / "compiled-object-audit.json")
assert len(audit) >= 61
changed = {name for name, summary in audit.items() if summary["changed_sections"]}
assert changed == set(scope["changed_objects"]), (changed, scope["changed_objects"])
archives = {}
linked_xnu = {}
xnu_dir = root / "build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG"
filelist = (xnu_dir / "link.filelist").read_text().splitlines()
newly_linked=set()
for group,names in scope.get("new_archive_members",{}).items():
    def members(directory):
        archive,=directory.glob("*.a")
        return {k for k in subprocess.check_output(["xcrun","ar","-t",archive],text=True).splitlines() if not k.startswith("__.SYMDEF")}
    before=members(base/"build-tree/build"/group)
    after=members(root/"build-tree/build"/group)
    assert before <= after and after-before==set(names),(group,before,after)
    newly_linked.update(str(Path(group)/n) for n in names)
for name in sorted(changed | newly_linked):
    sub = Path(name)
    if len(sub.parts) != 2:
        object_file = root / "build-tree/build" / sub
        assert object_file.is_relative_to(xnu_dir) and filelist.count(str(object_file)) == 1, sub
        linked_xnu[name] = digest(object_file)
        continue
    directory = root / "build-tree/build" / sub.parent
    libs = list(directory.glob("*.a"))
    assert len(libs) == 1, libs
    compiled=directory/sub.name
    staged_name=scope.get("link_aliases",{}).get(name,sub.name)
    members=subprocess.check_output(["xcrun","ar","-t",str(libs[0])],text=True).splitlines()
    assert members.count(staged_name)==1,(name,staged_name)
    linked_obj=directory/staged_name
    blob = subprocess.check_output(["xcrun", "ar", "p", str(libs[0]), staged_name])
    member=linked_obj.read_bytes()
    assert member and (blob==member or blob==member+b"\n"*((-len(member))%8)),name
    if staged_name!=sub.name:
        assert staged_name==sub.name.removesuffix(".o")+".late.o" and sub.name not in members and str(sub.parent/staged_name) in changed,name
    archives[name] = {"archive": str(libs[0].relative_to(root)),
                      "member": staged_name, "member_sha256":digest(linked_obj), "object_sha256": digest(compiled)}
for name, expected in scope.get("independent_driver_objects", {}).items():
    assert archives[name]["object_sha256"] == expected, (name,archives[name],expected)
actual = root / "build-tree/build/armcpu/ArmCpu.o"
symbols = subprocess.check_output(["xcrun", "nm", "-m", str(actual)], text=True)
assert any("weak" in line and "pong_touch_last_event_time" in line for line in symbols.splitlines())
linked = subprocess.check_output(["xcrun", "nm", "-m", str(root / "kernel/mach.development.pong.unstripped")], text=True)
assert any("(__TEXT_EXEC,__text) external _pong_touch_last_event_time" in line for line in linked.splitlines())
for symbol in scope.get('linked_symbols',[]):
    assert sum(line.rstrip().endswith('(__TEXT_EXEC,__text) external '+symbol) for line in linked.splitlines())==1,symbol
log = max(root.glob("build-*.log"), key=lambda file: file.stat().st_mtime_ns).read_text()
assert str(root / "build-tree/build/pong-power/libPongPower.a") in log
for key in ("armcpu", "pong-adreno"):
    report = root / "build-tree/build" / key / "build-report.json"
    assert str(root / "device/drivers") in report.read_text(), key
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-collector.py"), "verify"], check=True, stdout=subprocess.DEVNULL)
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-path.py"), "verify"], check=True, stdout=subprocess.DEVNULL)
if scope.get("metal"):
    subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-metal.py"), "verify"], check=True, stdout=subprocess.DEVNULL)
assert digest(root / "runtime/thor_metal_pool_payload.h") == digest(root / "build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h")
files = outputs | {Path(s) for s in ("package-v227.py", "build-kernel.sh", "thor-gpu.defconfig", "verify-channel-receipt.py", "read-witness.py",
                                      "runtime/final-inputs.json", "runtime/thor_metal_pool_payload.h")}
if scope.get("collector_path"):
    files.add(Path("build-tree/.cache/xnu-work/bsd/kern/thor_console_v172_payload.h"))
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(prepare / "stage-settings.py"), "verify"], check=True)
files.update(file.relative_to(root) for file in (prepare / "settings").rglob("*") if file.is_file())
files.add(Path("runtime/libpong-settings-v185.dylib"))
files.add(Path("build-tree/.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h"))
files.add(Path("runtime/ui-tag.txt"))
for name, expected in as_json(prepare / "evidence/recovery-host-inputs.json").items():
    relative = Path(name)
    assert not relative.is_absolute() and ".." not in relative.parts
    assert digest(prepare / relative) == expected, name
    files.add(Path("prepare") / relative)
for file in prepare.rglob("*"):
    if file.is_file() and (file.suffix in {".patch", ".py", ".sh"} or any(parent.name in {"evidence", "collector", "metal", "turnip"} for parent in file.parents)
                           or file.name in {"scope.json", "compiled-object-audit.json"}):
        files.add(file.relative_to(root))
lock = dict(parent_sha256=parent["image_sha256"], parent_source_lock_sha256=parent["source_lock_sha256"],
            parent_sources=inputs, modified_objects=sorted(changed), archive_objects=archives, linked_xnu_objects=linked_xnu,
            files={str(rel): digest(root / rel) for rel in sorted(files)})
(prepare / "source-lock.json").write_text(json.dumps(lock, indent=2) + "\n")
