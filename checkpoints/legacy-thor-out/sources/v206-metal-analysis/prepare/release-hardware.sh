#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
for n in {1..200}; do if test -e prepare/kernel.status; then break; fi; sleep 1; done
test "$(cat prepare/kernel.status)" = 0
python3.13 -I package-hardware.py package > package.json
python3.13 -I package-hardware.py verify > independent-verification.json
cmp package.json independent-verification.json
