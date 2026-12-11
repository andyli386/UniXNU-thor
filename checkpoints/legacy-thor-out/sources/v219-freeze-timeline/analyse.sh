#!/bin/bash
set -eu
d=$(cd "$(dirname "$0")" && pwd)
receipt="$1"
for ((i=0;i<75;i++)); do
 if test -s "$receipt/exit.code"; then break; fi
 sleep 2
done
test "$(cat "$receipt/exit.code")" = 0
cap=$(cat "$receipt/evidence-path")
test -s "$cap/manifest.json"
python3.13 -I "$d/intake.py" "$cap" >"$d/intake.log" 2>&1 &
pid=$!
python3.13 -I "$d/measure.py" "$cap" v219 >"$d/measure.log" 2>&1 &
mpid=$!
wait "$pid"
wait "$mpid" || { test -s "$d/v219/sb.tsv"; }
python3.13 -I "$d/timeline.py" >"$d/timeline.log"
