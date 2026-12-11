#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
runtime="$out/runtime"
py=/opt/homebrew/bin/python3.13
test -f "$out/core/build.ready"
test ! -e "$out/build-in-progress"
test ! -e "$out/kernel/build.ready"
test "$#" = 1
candidate=$1
test -f "$candidate"
/usr/bin/codesign --verify --strict "$candidate"
install -m 0755 "$candidate" "$runtime/libvulkan_freedreno.dylib"
"$py" -I "$out/generate-turnip-payload.py" \
  --bridge "$runtime/PongMetalBridge.dylib" --turnip "$runtime/libvulkan_freedreno.dylib" \
  --output "$runtime/thor_metal_pool_payload.h" --manifest "$runtime/turnip-payload-v162.json"
"$py" -I - "$out" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
runtime = out / 'runtime'
digest = json.loads((runtime / 'turnip-payload-v162.json').read_text())
expected = json.loads((runtime / 'payloads-v158.json').read_text())
if digest['rehearsal'] or digest['bridge_sha256'] != expected['bridge_sha256']:
    raise SystemExit('Unexpected source for Metal bridge')
files = {
    'ui_sha256': 'libpong-ui.dylib',
    'bridge_sha256': 'PongMetalBridge.dylib',
    'turnip_sha256': 'libvulkan_freedreno.dylib',
}
expected['turnip_sha256'] = digest['turnip_sha256']
for key, name in files.items():
    if hashlib.sha256((runtime / name).read_bytes()).hexdigest() != expected[key]:
        raise SystemExit(f'Signed payload input changed: {name}')
(runtime / 'payloads-v162.json').write_text(json.dumps(expected, indent=2) + '\n')
marker_file = out / 'kernel-markers.txt'
lines = marker_file.read_text().splitlines()
for marker in ('THOR TURNIP V162: staged', 'Pong Metal: handoff Turnip V162 active'):
    if marker not in lines:
        lines.append(marker)
marker_file.write_text('\n'.join(lines) + '\n')
script = out / 'device/scripts/build-xnu-ipados18.sh'
body = script.read_text()
anchor = '''if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
'''
hook = 'python3 "$ROOT/../thor-v162-stage-patches.py" xnu\n'
if body.count(hook) == 0:
    if body.count(anchor) != 1:
        raise SystemExit('Missing known previous-version stage anchor')
    script.write_text(body.replace(anchor, anchor + hook))
elif body.count(hook) != 1:
    raise SystemExit('Repeated v162 integration hook')
PY
cmp "$candidate" "$runtime/libvulkan_freedreno.dylib"
/usr/bin/codesign --verify --strict "$runtime/libvulkan_freedreno.dylib"
touch "$out/runtime/verified.ready"
