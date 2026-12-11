#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v156-switcher-cellular"
test "$out" = "$base/thor-out/v157-switcher-timeline"
test -e "$out/isolation.ready"
test ! -e "$out/kernel/kernel-ipados18-thor.macho"
lock="$out/build-in-progress"
mkdir "$lock"
trap 'rmdir "$lock"' EXIT

export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
runtime="$out/runtime/libpong-ui.dylib"
cmp "$old/runtime/libpong-ui.dylib" "$runtime"
/usr/bin/codesign --verify --strict "$THOR_APP_INSTALLER"
/usr/bin/codesign --verify --strict "$runtime"

"$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 8 --skip-image-verification \
    --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
    --config-path "$base/thor-out/v80/thor-gpu.defconfig" --artifact-dir "$out/kernel" \
    --thor-ui-runtime "$runtime" --thor-ui-runtime-tag v157-switcher-timeline

"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
    --native "$out/kernel/mach.development.pong" \
    --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
"$python" -I "$out/verify-copyinstr-v156.py"
"$python" -I "$out/verify-gpu-prep-v156.py"
/usr/bin/nm -j "$out/kernel/mach.development.pong" > "$out/kernel/symbols.txt"
for symbol in _sched_edge_dispatch _pong_cpu_preferred_idle_mask _thor_switcher_trace_arm; do
    grep -qx "$symbol" "$out/kernel/symbols.txt"
done
"$python" - "$out" <<'PY_VERIFY'
import mmap
import sys
from pathlib import Path

out = Path(sys.argv[1])
marker = b'PONG SWITCHER V157 SUMMARY:'
for name in ('mach.development.pong', 'kernel-ipados18-thor.macho'):
    path = out / 'kernel' / name
    with path.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as image:
        if image[:4] != b'\xcf\xfa\xed\xfe' or image.find(marker) == -1:
            raise SystemExit(f'v157 Mach-O marker missing: {name}')
    print(f'Verified v157 trace marker in {name} ({path.stat().st_size} bytes)')
PY_VERIFY
touch "$out/kernel/verified.ready"
