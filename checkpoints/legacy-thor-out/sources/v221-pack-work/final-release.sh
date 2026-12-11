#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/../v221-unified"
trap 'echo $? >prepare/final-script.status' EXIT
test "$(cat prepare/combined-integration.status)" = 0
python3.13 -IB - <<'PY'
from pathlib import Path
import hashlib,json
r=Path.cwd();p=r/'prepare';sf=p/'scope.json'; scope=json.loads(sf.read_bytes());m=scope['metal']
assert scope['added_selectors']=={'thor-qrtr-service-window':1}
assert 'REGDB_XIAOMI.BIN' in (r/'device/drivers/NativeUfs/ThorWifiFirmware.h').read_text()
assert m['name']=='PongMetalBridge.dylib' and (p/'evidence/combined-bridge-build.json').read_bytes()==(p/'evidence/combined-bridge-relink.json').read_bytes()
assert len(scope['changed_objects'])==4 and len(scope['independent_driver_objects'])==2
assert len(scope['patches'])>=10 and 'THOR WLAN V221: pcie0=gcc-observed' in scope['kernel_new_strings']
assert json.loads((p/'evidence/combined-rust-inputs.json').read_bytes())['compared_files']>=6380
assert 'PASS v221 top-level witness reader' in (p/'evidence/reader-v221-history.log').read_text()
scope['evidence']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted((p/'evidence').iterdir()) if f.is_file()}
sf.write_text(json.dumps(scope,indent=2)+'\n')
PY
bash prepare/build.sh
bash prepare/package.sh
