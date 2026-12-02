#!/bin/bash
# Exercise the wake state machine from the bootstrapped kernel tree.
set -euo pipefail
kernel=${1:?usage: run.sh path/to/xnu-work}
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
xcrun clang++ -std=c++17 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -I"$kernel/iokit/Kernel" "$here/wake.cpp" -o "$tmp/wake"
"$tmp/wake"
