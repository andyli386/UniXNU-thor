#!/bin/bash
set -euo pipefail
p=$(cd "$(dirname "$0")" && pwd)
cd "$p/.."
cap=$1
py=/opt/homebrew/bin/python3.13
"$py" -B "$p/intake.py" "$cap" > "$p/intake.log"
boot=$(cat "$p/boot.txt")
"$py" -B v216-diag-work/read-witness.py "$cap" "$boot" > "$p/edge.json"
"$py" -B "$p/events.py" "$cap" > "$p/records.tsv" 2>"$p/streams.txt"
"$py" -B "$p/terminal.py" "$cap" > "$p/evidence.txt"
