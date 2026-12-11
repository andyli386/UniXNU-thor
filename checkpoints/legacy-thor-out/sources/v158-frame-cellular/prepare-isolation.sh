#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v157-switcher-timeline"
out="$base/thor-out/v158-frame-cellular"
pristine="$base/thor-out/v112-app-present/build-tree/.cache/xnu-work"
cp -cRpP "$old/device" "$out/device"
cp -cRpP "$old/build-tree" "$out/build-tree"
cp -cRpP "$old/patches" "$out/patches"
mkdir "$out/kernel" "$out/runtime" "$out/v158-patches"
for file in thor-v157-stage-patches.py verify-copyinstr-v156.py verify-gpu-prep-v156.py; do cp -p "$old/$file" "$out/$file"; done
cp -p "$old/runtime/libpong-ui.dylib" "$out/runtime/libpong-ui.dylib"
for path in drivers patches/xnu; do
  test -L "$out/build-tree/$path"
  unlink "$out/build-tree/$path"
done
/opt/homebrew/bin/python3.13 - "$out" "$pristine" <<'PY'
from pathlib import Path
import hashlib, json, shutil, sys
out, pristine = map(Path, sys.argv[1:])
tree = out / 'build-tree'
work = tree / '.cache/xnu-work'
manifest = json.loads((out / 'patches/sources.json').read_text())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
for name, expected in manifest['before'].items():
    staged, source = work / name, pristine / name
    assert digest(staged) == manifest['after'][name], name
    assert digest(source) == expected, name
    shutil.copy2(source, staged)
# Discard only the cloned generated object trees. Make regenerates their absolute paths.
for name in ('ios-obj', 'ios-sym', 'ios-dst'):
    path = tree / 'build/xnu' / name
    assert path.parent.resolve() == (tree/'build/xnu').resolve()
    if path.is_symlink():
        raise SystemExit(f'unexpected linked object directory: {name}')
    if path.exists():
        shutil.rmtree(path)
assert not (out/'device/drivers/PongAdreno').is_symlink()
assert not (out/'device/scripts/build-xnu-ipados18.sh').is_symlink()
PY
cmp "$old/runtime/libpong-ui.dylib" "$out/runtime/libpong-ui.dylib"
/usr/bin/codesign --verify --strict "$out/runtime/libpong-ui.dylib"
touch "$out/isolation.ready"
df -h "$out"
printf 'v158 isolated build tree ready\n'
