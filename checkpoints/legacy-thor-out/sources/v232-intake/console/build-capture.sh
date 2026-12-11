#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
xcrun --sdk iphoneos clang -std=gnu11 -target arm64-apple-ios18.0 -Os -Wall -Wextra -Werror -dynamiclib -Wl,-no_fixup_chains -install_name /pong/libpong-console-v205.dylib console-v205.c -o libpong-console-v205.dylib
codesign --force --sign - --pagesize 4096 libpong-console-v205.dylib
codesign --verify --strict libpong-console-v205.dylib
xcrun dyld_info -validate_only libpong-console-v205.dylib
shasum -a 256 libpong-console-v205.dylib
