#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
thor=$(cd "$out/../.." && pwd)
base="$thor/v155-input-latency/settings-runtime"
/opt/homebrew/bin/python3.13 - "$out" "$base" <<'PY'
from pathlib import Path
import json, shutil, subprocess, sys
out, base = map(Path, sys.argv[1:])
old = base / 'ui_compat18-v155.c'
new = out / 'ui_compat18-v156.c'
source = old.read_text()
point = '    if(!strcmp(name,"SpringBoard")) {\n        keyboard_retire_old_images();'
assert source.count(point) == 1
new.write_text(source.replace(point,
    '    if(!strcmp(name,"SpringBoard")) {\n'
    '        extern void thor_switcher_timing_start(void);\n'
    '        thor_switcher_timing_start();\n'
    '        keyboard_retire_old_images();'))
shutil.copyfile(base / 'thor-app-exec.h', out / 'thor-app-exec.h')
recipe = json.loads((base / 'compile-settings-runtime.json').read_text())
recipe[recipe.index(str(old))] = str(new)
recipe[recipe.index('-o'):] = [str(out / 'switcher-timing.c'), '-o', str(out / 'libpong-ui.dylib.new')]
(out / 'compile-switcher-runtime.json').write_text(json.dumps(recipe, indent=2) + '\n')
subprocess.run(recipe, check=True)
PY
stock="$base/libpong-ui.dylib"
candidate="$out/libpong-ui.dylib.new"
/usr/bin/codesign --force --sign - --pagesize 4096 "$candidate"
/usr/bin/codesign --verify --strict "$candidate"
diff -u <(/usr/bin/nm -gjU "$stock" | LC_ALL=C sort) <(/usr/bin/nm -gjU "$candidate" | LC_ALL=C sort)
diff -u <(/usr/bin/otool -L "$stock" | tail -n+2) <(/usr/bin/otool -L "$candidate" | tail -n+2)
mv "$candidate" "$out/libpong-ui.dylib"
shasum -a256 "$out/libpong-ui.dylib"
