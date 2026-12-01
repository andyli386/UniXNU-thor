#!/usr/bin/env python3
"""kernel265.py <xnu-work> apply|check: the kernel edits of v265 on the tree of thor-v264, besides fb265.py: the witness
prints one line more.  Everything else (the log capture library of v264, thor_load.h's report while the panel is off,
the driver's kept modem) is v264's."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
WITNESS = 'osfmk/kern/thor_witness_v235.h'
TAIL = 'and the time is reported while the panel is off; carried: everything of v263 to v239, the v236 GPU hook, the v235 witness\\n");\n'
LINE = ('\tprintf("THOR WITNESS V265: the panel\'s brightness is no service in this version (v264 declared a class AppleARMBacklight and the '
        'system\'s own kext com.apple.driver.AppleARMPlatform has one of that name: the kernel of v264 ended at its first boot); carried: '
        'everything of v264 to v239, the v236 GPU hook, the v235 witness\\n");\n')
text = (root / WITNESS).read_text()
if sys.argv[2] == 'apply':
    assert text.count(TAIL) == 1 and 'THOR WITNESS V265' not in text, (text.count(TAIL), 'THOR WITNESS V265' in text)
    text = text.replace(TAIL, TAIL + LINE)
    (root / WITNESS).write_text(text)
ok = (root / WITNESS).read_text().count(LINE) == 1
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
