#!/bin/bash
# Run from a new recipe directory next to the traced v225 unified base and its pinned packaging dependencies.
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
test ! -e build-tree
bash prepare/clone.sh > prepare/clone.log
python3.13 -IB - <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
root = Path.cwd()
scope = json.loads((root / "prepare/scope.json").read_bytes())
for patch in scope["patches"]:
    candidate = root / "prepare" / patch["file"]
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == patch["sha256"]
    subprocess.run(["patch", "--batch", "--fuzz=0", "-s", "-p1", "-i", str(candidate)], cwd=root / patch["directory"], check=True)
PY
python3.13 -IB prepare/stage-collector.py stage
python3.13 -IB prepare/stage-path.py stage
if [ -f prepare/stage-metal.py ]; then python3.13 -IB prepare/stage-metal.py stage; fi
python3.13 -IB prepare/stage-settings.py stage
bash prepare/build.sh
bash prepare/package.sh
