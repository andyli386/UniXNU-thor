#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
base=/__THOR_ARCHIVE__/THOR_LEGACY
test "$out" = "$base/thor-out/v158-frame-cellular"
test -e "$out/isolation.ready"
test ! -e "$out/kernel/verified.ready"
lock="$out/build-in-progress"
mkdir "$lock"
trap 'rmdir "$lock"' EXIT

export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
if [[ ${1:-} != --verify-only ]]; then
runtime="$out/runtime/libpong-ui.dylib"
bridge="$out/runtime/PongMetalBridge.dylib"
/usr/bin/codesign --verify --strict "$THOR_APP_INSTALLER"
/usr/bin/codesign --verify --strict "$runtime"
/usr/bin/codesign --verify --strict "$bridge"
"$out/pack-v158.sh" --check-inputs

"$python" -I "$out/thor-v158-stage-patches.py" --driver
"$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 8 --skip-image-verification \
    --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
    --config-path "$base/thor-out/v80/thor-gpu.defconfig" --artifact-dir "$out/kernel" \
    --thor-ui-runtime "$runtime" --thor-ui-runtime-tag v158-frame-cellular

"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
    --native "$out/kernel/mach.development.pong" \
    --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
fi
"$python" -I "$out/verify-copyinstr-v156.py"
"$python" -I "$out/verify-gpu-prep-v156.py"
/usr/bin/nm -j "$out/kernel/mach.development.pong" > "$out/kernel/symbols.txt"
for symbol in _sched_edge_dispatch _pong_cpu_preferred_idle_mask _thor_switcher_trace_arm _thor_switcher_producer_record; do
    grep -qx "$symbol" "$out/kernel/symbols.txt"
done
"$python" - "$out" <<'PY_VERIFY'
import json
import mmap
import sys
from pathlib import Path

out = Path(sys.argv[1])
obj = out / 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
work = out / 'build-tree/.cache/xnu-work'
for subsystem, relative in (
    ('iokit', 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'),
    ('iokit', 'iokit/Kernel/MiniIOSurface.cpp'),
    ('osfmk', 'osfmk/arm/arm_init.c'),
):
    name = Path(relative).stem
    suffix = 'o.json' if Path(relative).suffix == '.c' else 'cpo.json'
    metadata = obj / subsystem / 'DEVELOPMENT' / f'{name}.{suffix}'
    raw = json.JSONDecoder().raw_decode(metadata.read_text().lstrip())[0]
    source = Path(raw['directory']) / raw['file']
    if source.resolve() != work / relative:
        raise SystemExit(f'Incorrect v158 compilation source for {name}: {source}')
    print(f'Verified compiler provenance for {relative}')

markers = (
    b'PONG SWITCHER V157 SUMMARY:',
    b'PONG SWITCHER V158 PRODUCER SUMMARY:',
    b'THOR MODEM V158: prereqs=fdt-verified',
    b'/private/var/pong/libpong-ui-v158-frame-cellular.dylib',
    (out / 'runtime/PongMetalBridge.dylib').read_bytes(),
    (out / 'runtime/libpong-ui.dylib').read_bytes(),
)
for name in ('mach.development.pong', 'kernel-ipados18-thor.macho'):
    path = out / 'kernel' / name
    with path.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as image:
        if image[:4] != b'\xcf\xfa\xed\xfe' or any(image.find(marker) == -1 for marker in markers):
            raise SystemExit(f'Verified v158 linkage identity missing: {name}')
    print(f'Verified v158 linkage in {name} ({path.stat().st_size} bytes)')
PY_VERIFY
touch "$out/kernel/verified.ready"
