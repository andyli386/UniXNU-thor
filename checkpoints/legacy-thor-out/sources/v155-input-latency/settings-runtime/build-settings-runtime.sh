#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$out/../../.." && pwd)
thor="$root/thor-out"
base="$thor/v147-import-concurrency/runtime"
source_touch="$thor/v119-display-route/runtime/touch.c"
touch_source="${1:-$source_touch}"
/opt/homebrew/bin/python3.13 - "$out" "$thor" "$base" "$source_touch" "$touch_source" <<'PY'
from pathlib import Path
import json
import shutil
import subprocess
import sys
out, thor, base, original_touch, source_touch = map(Path, sys.argv[1:])
source = (base / "ui_compat18-v147.c").read_text()
opening = "        pong_preferences_metal_smoke_start(run_probe);\n        return;"
assert source.count(opening) == 1
source = source.replace(opening, "        extern void thor_settings_navigation_timing_start(void);\n"
                        "        thor_settings_navigation_timing_start();\n" + opening)
variant = out / "ui_compat18-v155.c"
variant.write_text(source)
shutil.copyfile(base / "thor-app-exec.h", out / "thor-app-exec.h")
recipe = json.loads((thor / "v134-native-cadence/compile-v134-runtime-command.json").read_text())
native_source = thor / "v134-native-cadence/runtime/ui_compat18-v134.c"
recipe[recipe.index(str(native_source))] = str(variant)
recipe[recipe.index(str(original_touch))] = str(source_touch.resolve(strict=True))
recipe[recipe.index("-o"):]=[str(out / "settings-navigation-timing.c"), "-o", str(out / "libpong-ui.dylib.new")]
(out / "compile-settings-runtime.json").write_text(json.dumps(recipe, indent=2) + "\n")
subprocess.run(recipe, check=True)
PY
candidate="$out/libpong-ui.dylib.new"
stock="$base/libpong-ui.dylib"
/usr/bin/codesign --force --sign - --pagesize 4096 "$candidate"
/usr/bin/codesign --verify --strict "$candidate"
diff -u <(/usr/bin/nm -gjU "$stock" | LC_ALL=C sort) <(/usr/bin/nm -gjU "$candidate" | LC_ALL=C sort)
diff -u <(/usr/bin/otool -L "$stock" | tail -n+2) <(/usr/bin/otool -L "$candidate" | tail -n+2)
mv "$candidate" "$out/libpong-ui.dylib"
shasum -a256 "$out/libpong-ui.dylib"
