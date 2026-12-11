#!/bin/bash
set -euo pipefail
w=$(cd "$(dirname "$0")" && pwd -P)
r="$w/../v227-unified"
until test -f "$w/revised-tables-build.status"; do sleep 2; done
test "$(cat "$w/revised-tables-build.status")" = 0
test -s "$w/tables-verification.json"
bash "$w/release.sh" "$w/tables-verification.json"
