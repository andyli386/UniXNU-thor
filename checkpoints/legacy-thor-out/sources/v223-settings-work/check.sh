#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bash candidate/build-settings-trace.sh >compile.log 2>&1
xcrun clang -std=c11 -fblocks -fsanitize=address,undefined -g test-pages.m -o test-pages
xcrun clang -std=c11 -fblocks -fsanitize=address,undefined -DLIVE_PAGES -g test-pages.m -o test-live
./test-pages
./test-live
python3.13 -IB verify-image.py
