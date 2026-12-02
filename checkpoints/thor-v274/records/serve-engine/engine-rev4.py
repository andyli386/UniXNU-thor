#!/usr/bin/env python3
"""engine-rev4.py <tftp-engine.inc>: the fourth revision of the file service's engine (exact anchors; a second run refuses).
  A reader that acknowledges the block before the last one again (our last block was not heard) gets that block again at
  once; before, it waited for its timeout (two seconds, or the five of the modem's request)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'its last acknowledgement came again' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''            tftpData(t);
            tftpFlush(t, index);
            return;
        }
        if (block == t.sequence) {
            gTftpReadBytes += t.dataBytes;''', '''            tftpData(t);
            tftpFlush(t, index);
            return;
        }
        /* its last acknowledgement came again (our last block was not heard): that block goes again, at once */
        if (block + 1 == t.sequence) { t.pending = true; tftpFlush(t, index); return; }
        if (block == t.sequence) {
            gTftpReadBytes += t.dataBytes;''')
p.write_text(s)
print('engine: fourth revision')
