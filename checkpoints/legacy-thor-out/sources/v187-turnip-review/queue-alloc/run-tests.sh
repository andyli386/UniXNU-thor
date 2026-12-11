#!/bin/bash
set -eu -o pipefail
g=$(cd "$(dirname "$0")" && pwd)
for v in baseline patched; do
  /usr/bin/clang++ -std=c++17 -Werror -Wno-c++11-narrowing -fsanitize=address,undefined -I"$g/$v" "$g/replay.cpp" -o "$g/$v/replay"
  "$g/$v/replay" "$v" | tee "$g/$v/results.txt"
done
G="$g" python3 - <<'PY'
import json,os,subprocess
from pathlib import Path
g=Path(os.environ['G']);root=g.parents[2]
config=json.loads((root/'thor-out/v162-gpu-minimal/build-commands.json').read_text())
cmd=next(a[:] for a in config['compile'] if any(x.endswith('/tu_queue.cc') for x in a))
for i,x in enumerate(cmd):
 if x.endswith('/tu_queue.cc'):cmd[i]=str(g/'patched/src/freedreno/vulkan/tu_queue.cc')
 if x=='-o':cmd[i+1]=str(g/'patched/tu_queue.cc.o')
 if x=='-MF':cmd[i+1]=str(g/'patched/tu_queue.cc.o.d')
cmd.insert(1,'-I'+str(root/'thor-out/v162-gpu-minimal/src'))
with (g/'arm64-build.log').open('w') as f:
 r=subprocess.run(cmd,cwd=config['cwd'],stdout=f,stderr=subprocess.STDOUT)
if r.returncode: print((g/'arm64-build.log').read_text()[-5000:]);raise SystemExit(r.returncode)
PY
file "$g/patched/tu_queue.cc.o"
shasum -a 256 "$g/queue-submit-allocation.patch"
