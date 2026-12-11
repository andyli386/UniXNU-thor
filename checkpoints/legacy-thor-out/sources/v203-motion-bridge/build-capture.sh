#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
xcrun --sdk iphoneos clang -std=gnu11 -target arm64-apple-ios18.0 -Os -Wall -Wextra -Werror -dynamiclib -Wl,-no_fixup_chains -install_name /pong/libpong-console-v203.dylib console-v203.c -o libpong-console-v203.dylib
codesign --force --sign - --pagesize 4096 libpong-console-v203.dylib
codesign --verify --strict libpong-console-v203.dylib
xcrun dyld_info -validate_only libpong-console-v203.dylib
shasum -a 256 libpong-console-v203.dylib
