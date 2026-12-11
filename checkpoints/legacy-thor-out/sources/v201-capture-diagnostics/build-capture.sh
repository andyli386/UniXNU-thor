#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 prepare-consumer.py
xcrun --sdk iphoneos clang -target arm64-apple-ios18.0 -Os -Wall -Wextra -Werror -dynamiclib -Wl,-no_fixup_chains -install_name /pong/libpong-console-v201.dylib console-v201.c -o libpong-console-v201.dylib
codesign --force --sign - --pagesize 4096 libpong-console-v201.dylib
codesign --verify --strict libpong-console-v201.dylib
xcrun dyld_info -validate_only libpong-console-v201.dylib
shasum -a 256 libpong-console-v201.dylib
