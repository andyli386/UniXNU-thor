#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
cd "$out"
test -f "v186-patches/xnu.json"
test ! -e pack.ready
test ! -e boot-thor-unixnu-v186-cellular.img
py=/opt/homebrew/bin/python3.13
# The packaging wrapper is stopped until the reviewed kernel is in place.
ps -p 67362 -o stat= | rg -q T
for ((i=0;i<600;i++)); do
    if [[ -f kernel/build.ready && ! -d build-in-progress ]]; then break; fi
    if ! kill -0 67381 2>/dev/null && ! test -f kernel/build.ready; then
        echo 'Initial kernel build exited before completing'
        exit 1
    fi
    sleep 2
done
test -f kernel/build.ready
test ! -d build-in-progress
test ! -f pack.ready
# Restore the v185 source checked by the new cumulative overlay, then follow
# the same ordered source-patch replay as the release build.
work="$out/build-tree/.cache/xnu-work"
prior="$out/intermediate-build-inputs/0001-thor-salixp-fault-health.patch"
git -C "$work" apply --reverse --check "$prior"
git -C "$work" apply --reverse "$prior"
test "$(shasum -a 256 "$work/bsd/dev/pong_fts.c" | cut -d' ' -f1)" = 63e1233930b96e9c8024546b96b0fcecb8805e2fc613e45a56861c986434675d
"$py" -I rewind-xnu.py --restore-times
mv kernel/build.ready intermediate-build-inputs/first-kernel.ready
obj="$out/build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT"
for file in "$obj/pong_fts.o" "$obj/pong_fts.o.json"; do
    test ! -L "$file"
    if [[ -f "$file" ]]; then mv "$file" "intermediate-build-inputs/$(basename "$file")"; fi
done
"$out/build-kernel.sh" kernel
test -f kernel/build.ready
test "$(shasum -a 256 "$work/bsd/dev/pong_fts.c" | cut -d' ' -f1)" = 27443838371fe064f54a1033bb6586f32d9c93f3b458a3d62f393f642a238937
[[ "$obj/pong_fts.o" -nt intermediate-build-inputs/first-kernel.ready ]]
[[ build-tree/build/native-ufs/PongUfsTransport.o -nt intermediate-build-inputs/first-kernel.ready ]]
if [[ -f intermediate-build-inputs/pong_fts.o ]]; then
    if cmp -s "$obj/pong_fts.o" intermediate-build-inputs/pong_fts.o; then echo 'Old touch object persisted'; exit 1; fi
fi
test ! -f pack.ready
"$py" - <<'PY'
import json
from pathlib import Path
r=json.loads(Path('v186-patches/source-commits.json').read_text())
assert r['UniXNU-thor-touch']=='4413aaec9460b05ec75a5c19b79d72cf74050570'
assert r['NativeUfs']=='5341e8fb679a7bcd8d4cb2b5f5bc7c34fe96a6ba'
PY
touch reviewed-kernel.ready
kill -CONT 67362
