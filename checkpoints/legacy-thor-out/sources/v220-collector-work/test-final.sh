set -euo pipefail
cd "$(dirname "$0")"
for profile in normal san; do
 extra=""
 if test "$profile" = san; then extra="-fsanitize=address,undefined"; fi
 xcrun clang -std=gnu11 -g -O1 -fno-omit-frame-pointer -Wall -Wextra -Werror -Wno-unused-function $extra test.c -o "tests-final/$profile/bin/SpringBoard"
 cp "tests-final/$profile/bin/SpringBoard" "tests-final/$profile/bin/backboardd"
done
xcrun clang -std=gnu11 -g -O1 -Wall -Wextra -Werror -Wno-unused-function legacy.c -o tests-final/legacy/SpringBoard
cp tests-final/legacy/SpringBoard tests-final/legacy/backboardd
python3 verify_evidence.py
