#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
python3.13 -I prepare/stage.py
obj=build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG
for f in bsd/DEVELOPMENT/kern_exec.o iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo osfmk/DEVELOPMENT/task_policy.o; do
    test -s "$obj/$f"
    rm "$obj/$f" "$obj/$f.json"
done
./build-kernel.sh final
cp -p "$obj/mach.development.pong.unstripped" kernel/
