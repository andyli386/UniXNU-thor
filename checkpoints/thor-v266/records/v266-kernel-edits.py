#!/usr/bin/env python3
"""kernel266.py <xnu-work> apply|check: the kernel edits of v266 on the tree of thor-v265, besides brightness266.py:
the witness prints one line more.  Everything else is v265's."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
WITNESS = 'osfmk/kern/thor_witness_v235.h'
TAIL = ('the kernel of v264 ended at its first boot); carried: everything of v264 to v239, the v236 GPU hook, the v235 witness\\n");\n')
LINE = ('\tprintf("THOR WITNESS V266: the panel\'s brightness is a service again: a class of its own name (ThorPanelBacklight) whose '
        'published object answers that it is of Apple\'s class AppleARMBacklight, which v264 collided with; carried: everything of v265 '
        'to v239, the v236 GPU hook, the v235 witness\\n");\n')
text = (root / WITNESS).read_text()
if sys.argv[2] == 'apply':
    assert text.count(TAIL) == 1 and 'THOR WITNESS V266' not in text, (text.count(TAIL), 'THOR WITNESS V266' in text)
    text = text.replace(TAIL, TAIL + LINE)
    (root / WITNESS).write_text(text)
ok = (root / WITNESS).read_text().count(LINE) == 1
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
