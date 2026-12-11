from pathlib import Path
import os
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / "v170-session-progress"
if not (out / "baseline-copy.ready").is_file():
    raise SystemExit("Wait for the baseline copy")

def write(relative, text):
    path = out / relative
    if path.suffix == ".py":
        compile(text, str(path), "exec")
    path.write_text(text)

def copy(old, new, substitutions):
    text = (previous / old).read_text()
    for before, after in substitutions:
        if before not in text:
            raise SystemExit(f"Missing anchor {before!r} in {old}")
        text = text.replace(before, after)
    write(new, text)

def path_check(path):
    if path.resolve(strict=True) != path:
        raise SystemExit(f"Expected isolated build path {path}")
    if path.samefile(previous / path.relative_to(out)):
        raise SystemExit(f"Aliased v170 path {path}")

work = out / "build-tree/.cache/xnu-work"
for rel in ("device", "device/drivers/PongAdreno", "device/drivers/NativeUfs",
            "device/drivers/PongPower", "device/scripts/build-xnu-ipados18.sh",
            "device/mac-build", "build-tree/.cache/xnu-work",
            "build-tree/.cache/xnu-work/.git/objects", "build-tree/build",
            "build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo"):
    path_check(out / rel)
for confined in ("device", "build-tree", "runtime"):
    for here, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(here) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f"Retained link onto v170: {path}")
if (work / ".git/objects/info/alternates").exists():
    raise SystemExit("XNU checkout borrows git objects")
git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
own_git = subprocess.check_output(
    ["git", "-C", str(work), "rev-parse", "--path-format=absolute", "--git-common-dir"],
    text=True, env=git_env,
).strip()
if Path(own_git).resolve(strict=True) != work / ".git":
    raise SystemExit("XNU git metadata is shared")

header = out / "runtime/thor_metal_pool_payload.h"
text = header.read_text()
if text.count(str(previous) + "/runtime/") != 2:
    raise SystemExit("Missing v170 runtime include anchors")
header.write_text(text.replace(str(previous) + "/runtime/", str(out) + "/runtime/"))
(out / "v171-patches").mkdir(exist_ok=True)
copy("rebase-derived-v170.py", "rebase-derived-v171.py",
     [("'v169-freeze-recovery'", repr(previous.name)), ("retains a v169 path", "retains a v170 path")])
copy("build-kernel.sh", "build-kernel.sh", [(previous.name, out.name)])
copy("pack-v170.py", "pack-v171.py", [
    ("candidate = out / 'boot-thor-unixnu-v170-session-progress.img'",
     "candidate = out / 'boot-thor-unixnu-v171-freeze-diagnostics.img'"),
    ("previous = out.parent / 'v169-freeze-recovery'", "previous = out.parent / 'v170-session-progress'"),
    ("template = previous / 'boot-thor-unixnu-v169-freeze-recovery.img'",
     "template = previous / 'boot-thor-unixnu-v170-session-progress.img'"),
    ('config = config.replace(old_title, b\'[ui]\\ntitle = "Thor v170 Session Progress"\')',
     'config = config.replace(old_title, b\'[ui]\\ntitle = "Thor v171 Freeze Diagnostics"\')'),
    ('title = "Thor v169 Freeze Recovery"', 'title = "Thor v170 Session Progress"'),
    ("pack-v170.", "pack-v171."), ("kernel matches v169.", "kernel matches v170."),
    ("Readback verified for Thor v170", "Readback verified for Thor v171")])
copy("run-v170.sh", "run-v171.sh", [
    ("v169-freeze-recovery", "v170-session-progress"), ("v170.py", "v171.py"),
    ("verify-v170-kernel.py", "verify-v171-kernel.py")])
copy("verify-v170-kernel.py", "verify-v171-kernel.py", [
    ("v170 did not build with the proven v169", "v171 did not build with the proven v170"),
    ("Verified byte-identical v169 source", "Verified byte-identical v170 source"),
    ("v170 linkage", "v171 linkage"),
    ("""if digest(work / display['file']).hex() != display['after_sha256']:
    raise SystemExit('The compiled v170 display source differs from the verified patch')""",
     """patches = out / 'v171-patches'
extra = patches / 'xnu.json'
extra_sources = json.loads(extra.read_text())['after'] if extra.is_file() else {}
expected = {display['file']: display['after_sha256'], **extra_sources}
for relative, sha256 in expected.items():
    if digest(work / relative).hex() != sha256:
        raise SystemExit(f'The compiled XNU source differs from the verified patch: {relative}')
device_manifest = patches / 'device.json'
if device_manifest.is_file():
    for relative, sha256 in json.loads(device_manifest.read_text()).items():
        if digest(out / 'device' / relative).hex() != sha256:
            raise SystemExit(f'The compiled device source differs from the verified patch: {relative}')""")])
copy("temporary-boot-v170.sh", "temporary-boot-v171.sh", [(previous.name, out.name), ("v170", "v171")])
copy("build-and-boot-v170.sh", "build-and-boot-v171.sh", [
    (previous.name, out.name),
    ('temporary-boot-v170', 'temporary-boot-v171'),
    ('run-v170.sh', 'run-v171.sh')])
copy("rewind-xnu.py", "rewind-xnu.py", [
    ("for folder, scope in steps:\n", """
display_dir = root / 'v170-patches'
display = json.loads((display_dir / 'display-source-hashes.json').read_text())
relative = display['file']
patch = '0001-thor-disable-interaction-mmio-by-default.patch'
verify(display_dir, {patch: display['patch_sha256']})
verify(work, {relative: display['after_sha256']})
stat = (work / relative).stat()
times[relative] = [display['after_sha256'], stat.st_atime_ns, stat.st_mtime_ns]
command = ['git', '-C', str(work), 'apply', '--reverse']
subprocess.run(command + ['--check', str(display_dir / patch)], check=True)
subprocess.run(command + [str(display_dir / patch)], check=True)
verify(work, {relative: display['baseline_sha256']})

for folder, scope in steps:
""")])
builder = Path("device/scripts/build-xnu-ipados18.sh")
text = (out / builder).read_text()
anchor = 'python3 "$ROOT/../v170-patches/apply-display.py" "$ROOT/.cache/xnu-work"\n'
if text.count(anchor) != 1:
    raise SystemExit("Expected exactly one v170 base overlay")
text = text.replace(anchor, anchor + """if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
if [ -s "$ROOT/../v171-patches/xnu.json" ]; then
  python3 "$ROOT/../v171-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
""")
write(builder, text)
(out / "build-kernel.sh").chmod(0o755)
for script in ("build-kernel.sh", "run-v171.sh", "temporary-boot-v171.sh",
               "build-and-boot-v171.sh", builder):
    subprocess.run(["/bin/bash", "-n", str(out / script)], check=True)
(out / "isolation.ready").touch()
print("v171 build isolation ready")
