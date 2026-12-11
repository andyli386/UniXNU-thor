#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v158-frame-cellular"
out="$base/thor-out/v159-fence-modem"
test ! -e "$out/isolation.ready"
cp -cRpP "$old/device" "$out/device"
cp -cRpP "$old/build-tree" "$out/build-tree"
cp -cRpP "$old/patches" "$out/patches"
cp -cRpP "$old/v158-patches" "$out/v158-patches"
mkdir "$out/kernel" "$out/runtime" "$out/v159-patches"
for file in thor-v157-stage-patches.py thor-v158-stage-patches.py verify-copyinstr-v156.py verify-gpu-prep-v156.py; do
  cp -p "$old/$file" "$out/$file"
done
cp -p "$old/runtime/libpong-ui.dylib" "$old/runtime/PongMetalBridge.dylib" "$old/runtime/payloads-v158.json" "$out/runtime/"
sed 's|v158-frame-cellular/runtime/PongMetalBridge.dylib|v159-fence-modem/runtime/PongMetalBridge.dylib|'   "$old/runtime/thor_metal_pool_payload.h" > "$out/runtime/thor_metal_pool_payload.h"
for path in drivers patches/xnu; do
  test -L "$out/build-tree/$path"
  unlink "$out/build-tree/$path"
done
power="$out/device/drivers/PongPower"
test -L "$power"
power_src=$(/opt/homebrew/bin/python3.13 -c 'from pathlib import Path; from sys import argv; print(Path(argv[1]).resolve(strict=True))' "$power")
unlink "$power"
cp -cRpP "$power_src" "$power"
test ! -L "$power"
test ! -L "$out/device/drivers/PongAdreno"
test ! -L "$out/device/scripts/build-xnu-ipados18.sh"
/opt/homebrew/bin/python3.13 - "$old" "$out" <<'PY'
from pathlib import Path
import hashlib, json, shutil, subprocess, sys
old, out = map(Path, sys.argv[1:])
tree = out / "build-tree"
work = tree / ".cache/xnu-work"
v158 = json.loads((out / "v158-patches/sources.json").read_text())["xnu"]
v157 = json.loads((out / "patches/sources.json").read_text())
def verify(directory, entries):
    for name, digest in entries.items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"baseline source mismatch: {directory / name}")
for manifest, patch_dir in ((v158, out / "v158-patches"), (v157, out / "patches")):
    verify(work, manifest["after"])
    verify(patch_dir, manifest["patches"])
    for name in reversed(tuple(manifest["patches"])):
        command = ["git", "-C", str(work), "apply", "--reverse"]
        subprocess.run(command + ["--check", str(patch_dir / name)], check=True)
        subprocess.run(command + [str(patch_dir / name)], check=True)
    verify(work, manifest["before"])
for name in ("ios-obj", "ios-sym", "ios-dst"):
    path = tree / "build/xnu" / name
    if path.is_symlink():
        raise SystemExit(f"unexpected linked object directory: {path}")
    if path.exists():
        shutil.rmtree(path)
settings = json.loads((old / "PONG_BUILD_RESULT.json").read_text())["settings"]
omitted = {"XNU_BUILD_DSYM", "XNU_OWNER_CACHE_VOLUME_UUID", "XNU_OWNER_DATA_VOLUME_UUID", "XNU_OWNER_ROOT_VOLUME_UUID"}
config = []
for key, value in settings.items():
    if key.startswith("XNU_") and key not in omitted:
        config.append("CONFIG_" + key + "=" + {"0": "n", "1": "y"}.get(value, value))
(out / "thor-gpu.defconfig").write_text("\n".join(config) + "\n")
PY
/usr/bin/codesign --verify --strict "$out/runtime/libpong-ui.dylib"
/usr/bin/codesign --verify --strict "$out/runtime/PongMetalBridge.dylib"
touch "$out/isolation.ready"
printf 'Isolated v159 tree and exact v158 build settings ready\n'
