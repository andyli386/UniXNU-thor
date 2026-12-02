#!/usr/bin/env python3
"""kernel279.py <xnu-work> apply|check: the witness line of v279 (the modem's files served from its firmware volume).  The
line goes after the last witness line of the tree (the one of v277); it is found by its words, not by a hand-written tail."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
W = 'osfmk/kern/thor_witness_v235.h'
MARK = 'carried: everything of v276 to v239'
LINE = ('\tprintf("THOR WITNESS V279: the file service of the modem serves its configuration files (/readonly/firmware/, the firmware volume '
        'of the modem slot, read by path through the storage driver) after the check file it writes in memory (on v273 and v277 the modem '
        'asked for image/modem_pr/mcfg/... and was refused; a Linux phone serves them the same way and its modem leaves OFFLINE); carried: '
        'everything of v277 to v239, the v236 GPU hook, the v235 witness\\n");\n')
path = root / W
text = path.read_text()
if mode == 'apply' and text.count(LINE) != 1:
    assert text.count(MARK) == 1, (text.count(MARK),)
    at = text.index(MARK)
    end = text.index('");', at) + 3          # the end of that line's string
    assert text[end:end + 1] == '\n', repr(text[end:end + 4])
    text = text[:end + 1] + LINE + text[end + 1:]
    path.write_text(text)
text = path.read_text()
ok = text.count(LINE) == 1 and text.count(MARK) == 1 and text.index(MARK) < text.index(LINE)
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
