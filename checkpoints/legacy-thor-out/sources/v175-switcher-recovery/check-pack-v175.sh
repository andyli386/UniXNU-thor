#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
base=$(dirname "$out")
stage=$(mktemp -d "$out/pack-replay-v175.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
ln -s "$base/v174-cellular" "$stage/v174-cellular"
ln -s "$base/v164-frame-modem" "$stage/v164-frame-modem"
copy="$stage/v175"
mkdir -p "$copy/v175-patches" "$copy/kernel"
cp "$out/pack-v175.py" "$copy/pack-v175.py"
ln -s "$base/v173-swipe-recovery/kernel/kernel-ipados18-thor.macho" "$copy/kernel/kernel-ipados18-thor.macho"
python=/opt/homebrew/bin/python3.13
"$python" -I "$copy/pack-v175.py"
rm "$copy/boot-thor-unixnu-v175-switcher-recovery.img"
"$python" -I - "$copy" <<'PY'
from pathlib import Path
import runpy
import sys
import tomllib

copy = Path(sys.argv[1])
helpers = runpy.run_path(str(copy.parent / 'v164-frame-modem/pack-v164.py'))
template = copy.parent / 'v174-cellular/boot-thor-unixnu-v174-cellular.img'
offset, _, _ = helpers['android_layout'](template)
menu = tomllib.loads(helpers['fat_read'](f'{template}@@{offset}', helpers['TOML']).decode())
args, = (entry['args'] for entry in menu['entry'] if entry.get('type') == 'xnu')
assert len(args) == 1022
(copy / 'v175-patches/boot-args.txt').write_text(args + ' \n')
PY
"$python" -I "$copy/pack-v175.py"
echo 'Verified both default and optional boot argument pack paths without booting.'
