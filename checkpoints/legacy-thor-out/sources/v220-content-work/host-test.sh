set -eu
cd "$(dirname "$0")"
for leaf in base candidate; do
  flags=
  if [ "$leaf" = candidate ]; then flags=-DCONTENT; fi
  clang -std=gnu11 -g -O1 -Werror -Wall -Wextra -Wno-unused-function -fsanitize=address,undefined $flags -I"$leaf" -I"$leaf/prepare/collector" verify.c -o "$leaf/replay"
  "$leaf/replay" ../recovery-v219-history-*/v219-timeline.tsv > "$leaf/events.txt"
done
sed -E 's/ fp=[a-f0-9]+ fp_swap=[0-9]+\/[0-9]+ fp_us=[0-9]+\/[0-9]+ fp_n=[0-9]+$//' candidate/events.txt | sed -E 's/ pid=[0-9]+ / pid=HOST /' > candidate/normalized.txt
sed -E 's/ pid=[0-9]+ / pid=HOST /' base/events.txt | cmp - candidate/normalized.txt
rg -c '^' candidate/events.txt
rg -c ' fp=' candidate/events.txt
echo PASS v219 entire-boot replay in 17-byte chunks; echo PASS original event order, reason, event timing, queue evidence preserved
rg ' fp=' candidate/events.txt | tail -2
