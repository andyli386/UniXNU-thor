#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
cd "$out"
py=/opt/homebrew/bin/python3.13
test -f rewind.ready
test ! -f pack.ready
test ! -f boot-thor-unixnu-v187-cellular.img
test ! -d first-compiled-inputs
test -f v187-patches/pending/"$3"
for ((i=0;i<600;i++)); do
  if [[ -f build-v187.status ]]; then break; fi
  sleep 2
done
test -f kernel/build.ready
test ! -d build-in-progress
test ! -f pack.ready
rg -q 'Waiting for the idle-gated display probe review' build-v187.log
mkdir first-compiled-inputs
work="$PWD/build-tree/.cache/xnu-work"
obj="$PWD/build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT"
"$py" - <<'PY'
from pathlib import Path
import json, shutil, subprocess, hashlib
out=Path.cwd()
st=out/'v187-patches'
archive=out/'first-compiled-inputs'
work=out/'build-tree/.cache/xnu-work'
meta=json.loads((st/'xnu.json').read_text())
for name,digest in meta['after'].items():
    assert hashlib.sha256((work/name).read_bytes()).hexdigest()==digest,name
for name,digest in reversed(meta['patches'].items()):
    patch=st/name
    assert hashlib.sha256(patch.read_bytes()).hexdigest()==digest,name
    subprocess.run(['git','-C',str(work),'apply','--reverse','--check',str(patch)],check=True)
    subprocess.run(['git','-C',str(work),'apply','--reverse',str(patch)],check=True)
    shutil.move(patch,archive/name)
for name,digest in meta['before'].items():
    assert hashlib.sha256((work/name).read_bytes()).hexdigest()==digest,name
shutil.move(st/'xnu.json',archive/'xnu.json')
PY
"$py" -I v187-patches/apply-xnu.py --stage "$out"/v187-patches/pending/*.patch
"$py" -c 'import json,sys;from pathlib import Path;assert json.loads(Path("v187-patches/xnu.json").read_text())["after"]["iokit/Kernel/MiniIOMobileFramebuffer.cpp"]==sys.argv[1]' "$1"
test "$(git -C ../../thor-v187-commits/UniXNU-thor-display rev-parse "$2^{commit}")" = "$2"
"$py" -I rewind-xnu.py --restore-times
for f in MiniIOMobileFramebuffer.cpo MiniIOMobileFramebuffer.cpo.json; do test ! -L "$obj/$f"; mv "$obj/$f" first-compiled-inputs/; done
mv kernel/build.ready first-compiled-inputs/first-kernel.ready
mv build-v187.log build-v187.status first-compiled-inputs/
touch v187-patches/display-review.ready
/bin/bash build-release.sh
test "$(<build-v187.status)" = 0
test "$obj/MiniIOMobileFramebuffer.cpo" -nt first-compiled-inputs/first-kernel.ready
if cmp -s "$obj/MiniIOMobileFramebuffer.cpo" first-compiled-inputs/MiniIOMobileFramebuffer.cpo; then exit 1; fi
