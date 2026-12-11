#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
py=/opt/homebrew/bin/python3.13
obj=build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG
rm -f "$obj"/bsd/DEVELOPMENT/kern_exec.{o,o.json} "$obj"/osfmk/DEVELOPMENT/task_policy.{o,o.json}
./build-kernel.sh final
"$py" -I - <<'PY'
import json,hashlib,shutil,subprocess
from pathlib import Path
root=Path.cwd();o=root/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
cc=json.loads((o/'bsd/DEVELOPMENT/kern_exec.o.json').read_text().strip().rstrip(','))
assert Path(cc['file']).resolve()==root/'build-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
taskcc=json.loads((o/'osfmk/DEVELOPMENT/task_policy.o.json').read_text().strip().rstrip(','))
assert Path(taskcc['file']).resolve()==root/'build-tree/.cache/xnu-work/osfmk/kern/task_policy.c'
syms=root/'kernel/mach.development.pong.unstripped';shutil.copy2(o/syms.name,syms)
files=(syms,root/'kernel/kernel-ipados18-thor.macho',root/'kernel/mach.development.pong')
records={p.name:dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',str(p)],text=True).split()[1]) for p in files}
assert len({r['uuid'] for r in records.values()})==1
(root/'kernel/symbols.json').write_text(json.dumps(records,indent=2)+'\n')
PY
for mode in private control; do
  "$py" -I package-v205.py package "$mode" > "$mode-package.json"
  "$py" -I package-v205.py verify "$mode" > "$mode-verify.json"
  cmp "$mode-package.json" "$mode-verify.json"
done
"$py" -I prepare/audit-pair.py > verified-pair.json
