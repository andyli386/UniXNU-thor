#!/bin/bash
set -euo pipefail
review=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$review/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/thor-metal-replay.XXXXXX")
trap 'rm -rf "$out"' EXIT
baseline="$root/thor-out/v158-metal-staging/bridge"
cp "$baseline/NativeBridgeMetalFrontend.mm" "$baseline/PongSurfaceHandoff.h" "$out/"
(cd "$out" && git apply --check "$review/0001-metal-release-empty-completion-group.patch" && git apply "$review/0001-metal-release-empty-completion-group.patch")
cmp "$out/NativeBridgeMetalFrontend.mm" "$review/patched/NativeBridgeMetalFrontend.mm"
python3 - "$review" "$out" <<'PY'
import json,os,subprocess,sys
from pathlib import Path
review,out=map(Path,sys.argv[1:])
for kind in ('control','patched'):
 argv=json.loads((review/kind/'compile-command.json').read_text())
 argv[argv.index('-o')+1]=str(out/(kind+'.o'))
 if kind=='patched': argv[argv.index('-c')+1]=str(out/'NativeBridgeMetalFrontend.mm')
 subprocess.run(argv,check=True)
for impl,tag in enumerate(('original','empty-inline')):
 exe=out/tag
 subprocess.run(['xcrun','clang++','-std=c++17','-fblocks','-fobjc-arc','-framework','Foundation','-framework','Metal',review/('matrix-'+tag+'.mm'),'-o',exe],check=True)
 for failed in (0,1):
  for same,count,cb in ((0,0,0),(0,1,0),(1,0,0),(1,0,1),(1,1,1)):
   subprocess.run([exe,*map(str,(same,count,cb,failed,impl))],check=True)
PY
