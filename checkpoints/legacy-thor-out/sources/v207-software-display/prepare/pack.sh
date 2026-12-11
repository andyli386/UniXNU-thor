#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
for i in {1..240}; do if [[ -e build-release.status ]]; then break; fi; sleep 2; done
[[ "$(cat build-release.status)" == 0 ]]
cmp ../v206-optimized/runtime/final-inputs.json runtime/final-inputs.json
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
/opt/homebrew/bin/python3.13 -B package-v207.py package > packaging.json
/opt/homebrew/bin/python3.13 -B package-v207.py verify > verification.json
cmp packaging.json verification.json
