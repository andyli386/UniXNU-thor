#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
cd "$out"
pid=$(cat build-v157.pid)
while [ ! -f kernel/verified.ready ]; do
  state=$(ps -p "$pid" -o stat= | tr -d '[:space:]') || true
  if [ -z "$state" ] || [[ "$state" = Z* ]]; then
    if [ -f kernel/verified.ready ]; then break; fi
    printf 'Kernel build ended without a verification receipt\n' >&2
    exit 1
  fi
  sleep 5
done
for component in iokit osfmk bsd; do
    grep -qx "SOURCE_DIR=$out/build-tree/.cache/xnu-work" "build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/$component/DEVELOPMENT/Makefile"
done
exec /bin/bash "$out/pack-v157.sh" "$out/kernel/kernel-ipados18-thor.macho" \
    "$out/boot-thor-unixnu-v157-switcher-timeline.img"
