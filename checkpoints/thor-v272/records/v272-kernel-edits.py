#!/usr/bin/env python3
"""kernel272.py <xnu-work> apply|check: the kernel edit of v272 on the tree of thor-v271: one line more in the witness
(the change of this version is in the GPU driver, drivers/PongAdreno: the cache of prepared pages)."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
WITNESS = 'osfmk/kern/thor_witness_v235.h'
TAIL271 = 'carried: everything of v270 to v239, the v236 GPU hook, the v235 witness\\n");\n'
LINE272 = ('\tprintf("THOR WITNESS V272: the GPU driver keeps the pages of freed buffer objects that a buffer object of the same size '
           'takes again (until v271 every allocation of the render server wired 32 to 64 MiB afresh, 8 to 21 ms, three in every frame, and '
           'every free unwired them; /chosen thor-gpu-bo-cache says the most it keeps in MiB); carried: everything of v271 to v239, '
           'the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE272) != 1:
            assert text.count(TAIL271) == 1, (text.count(TAIL271),)
            text = text.replace(TAIL271, TAIL271 + LINE272)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE272) == 1 and text.count(TAIL271) == 1 and text.index(TAIL271) < text.index(LINE272)


ok = witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
