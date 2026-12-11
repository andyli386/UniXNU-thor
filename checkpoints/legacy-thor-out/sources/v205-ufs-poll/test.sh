#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 - <<'PY'
from pathlib import Path
for name,root in [('control','../v204-freeze-repair-final'),('candidate','.')]:
    s=(Path(root)/'device/drivers/NativeUfs/RootCommands.h').read_text()
    a=s.index('struct HardwareTransferPort')
    b=s.index('\n};',a)+3
    Path(name+'-port.inc').write_text(s[a:b]+'\n')
PY
xcrun clang++ -arch arm64 -std=c++17 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined host-replay.cc -o host-replay
./host-replay