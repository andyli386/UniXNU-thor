#!/bin/bash
set -eu
root="$1"
test "$(cat "$root/exit.code")" = 0
cap=$(cat "$root/evidence-path")
test "$(cat "$cap/capture.status")" = 0
p=v219-rate-work
python3.13 -I "$p/intake.py" "$cap" > "$p/intake.log" &
first=$!
python3.13 -I "$p/measure.py" "$cap" v218 > "$p/measure.log" &
second=$!
wait "$first"
wait "$second"
python3.13 -I "$p/phases.py" > "$p/phases.log"
python3.13 -I "$p/counters.py" > "$p/counters.log"
python3.13 -I "$p/report.py" > "$p/summary.log"
