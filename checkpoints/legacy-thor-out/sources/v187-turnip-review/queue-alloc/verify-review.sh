#!/bin/bash
set -euo pipefail
review=$(cd "$(dirname "$0")" && pwd)
project=$(cd "$review/../../.." && pwd)
scratch=$(mktemp -d "${TMPDIR:-/tmp}/thor-queue-review.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
for v in baseline patched; do
 mkdir -p "$scratch/$v/src/freedreno/vulkan"
 cp "$project/thor-out/v162-gpu-minimal/src/tu_queue.cc" "$scratch/$v/src/freedreno/vulkan/"
done
(cd "$scratch/patched"; git apply --check "$review/queue-submit-allocation.patch"; git apply "$review/queue-submit-allocation.patch"; git apply --check "$review/visibility-replacement.patch"; git apply "$review/visibility-replacement.patch")
python3 - "$scratch" <<'PY'
import hashlib,sys
from pathlib import Path
root=Path(sys.argv[1])
for v in ('baseline','patched'):
 d=root/v; a=(d/'src/freedreno/vulkan/tu_queue.cc').read_text()
 if v=='baseline':
  assert hashlib.sha256(a.encode()).hexdigest()=='1d6fc3ddc62c588511f2deb0081a2c91290dc8c94e4950354025d49bbae0281a'
 (d/'queue.inc').write_text(a[a.index('static VkResult\nqueue_submit(struct vk_queue'):a.index('\nVkResult\ntu_queue_init(')])
 (d/'visibility.inc').write_text(a[a.index('   mtx_lock(&dev->vis_stream_mtx);'):a.index('   /* Attach a reference to the BO')])
PY
for v in baseline patched; do
 clang++ -std=c++17 -Werror -Wno-c++11-narrowing -fsanitize=address,undefined -I"$scratch/$v" "$review/replay.cpp" -o "$scratch/$v/queue"
 "$scratch/$v/queue" "$v"
 clang++ -std=c++17 -fsanitize=address,undefined -I"$scratch/$v" -x c++ - < "$review/visibility/replay-visibility.cpp" -o "$scratch/$v/visibility"
 "$scratch/$v/visibility" "$v"
done
python3 - "$project" "$scratch" <<'PY'
from pathlib import Path
import json,subprocess,sys
root,d=map(Path,sys.argv[1:])
spec=json.loads((root/'thor-out/v162-gpu-minimal/build-commands.json').read_text())
cmd=next(a[:] for a in spec['compile'] if any(s.endswith('/tu_queue.cc') for s in a))
for i,x in enumerate(cmd):
 if x.endswith('/tu_queue.cc'):cmd[i]=str(d/'patched/src/freedreno/vulkan/tu_queue.cc')
 if x=='-o':cmd[i+1]=str(d/'patched/tu_queue.o')
 if x=='-MF':cmd[i+1]=str(d/'patched/tu_queue.o.d')
cmd.insert(1,'-I'+str(root/'thor-out/v162-gpu-minimal/src'))
subprocess.run(cmd,cwd=spec['cwd'],check=True)
subprocess.run(['file',str(d/'patched/tu_queue.o')],check=True)
PY
