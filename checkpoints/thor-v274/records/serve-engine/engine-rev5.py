#!/usr/bin/env python3
"""engine-rev5.py <tftp-engine.inc>: the fifth revision of the file service's engine, after an independent reading (exact
anchors; a second run refuses).  A client could hold a place all day: any packet from its port gave the transfer thirty
seconds more, and its last block or its acknowledgement of the block before the last, coming again, did so too.  From here
a transfer lives thirty seconds (or its timeout and five seconds) past the last word that MOVED it: the acknowledgement of
a read's block, a write's next block; the client's last block coming again keeps a live write at most four times, and a
finished write or a read not at all."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'unsigned repeats;' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''    uint32_t node, port, sequence, block, timeout, tries, options;
''', '''    uint32_t node, port, sequence, block, timeout, tries, options;
    unsigned repeats;                      /* how many times the client's last block came again since the transfer moved */
''')
edit('''    if (!t.used || t.retiring || t.node != srcNode || t.port != srcPort) return;
    t.life = tftpNow() + (t.timeout + 5000 > kTftpLifeMs ? t.timeout + 5000 : kTftpLifeMs);
    if (n < 2) return;
''', '''    if (!t.used || t.retiring || t.node != srcNode || t.port != srcPort) return;
    /* A transfer lives thirty seconds (or its timeout and five seconds) past the last word of its client that MOVED it;
     * a packet that moves nothing does not keep it (a reading found that any packet did, so a client could hold a place
     * all day by repeating one block or one acknowledgement) */
    const uint64_t life = tftpNow() + (t.timeout + 5000 > kTftpLifeMs ? t.timeout + 5000 : kTftpLifeMs);
    const uint64_t before = t.life;
    if (n < 2) return;
''')
edit('''            t.oack = false;
            tftpData(t);
            tftpFlush(t, index);
            return;
        }
        /* its last acknowledgement came again (our last block was not heard): that block goes again, at once */
        if (block + 1 == t.sequence) { t.pending = true; tftpFlush(t, index); return; }
        if (block == t.sequence) {
            gTftpReadBytes += t.dataBytes;
''', '''            t.oack = false;
            t.life = life;
            tftpData(t);
            tftpFlush(t, index);
            return;
        }
        /* its last acknowledgement came again (our last block was not heard): that block goes again, at once; it moves nothing,
         * so the read is let go at its time if nothing else comes */
        if (block + 1 == t.sequence) { const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }
        if (block == t.sequence) {
            t.life = life;
            gTftpReadBytes += t.dataBytes;
''')
edit('''        if (block == t.sequence) { t.pending = true; tftpFlush(t, index); return; }   /* its block came again: our acknowledgement goes again, at once */
        if (t.done || t.pending || block != t.sequence + 1) return;
''', '''        if (block == t.sequence) {                                       /* its block came again: our acknowledgement goes again, at once */
            const bool finished = t.done;
            t.pending = true;
            tftpFlush(t, index);
            t.life = before;                                            /* what was said goes again, and the time is as it was */
            if (!finished && ++t.repeats < kTftpTries) t.life = life;    /* our acknowledgement was not heard: at most four such keep it */
            return;
        }
        if (t.done || t.pending || block != t.sequence + 1) return;
        t.life = life;
        t.repeats = 0;
''')
p.write_text(s)
print('engine: fifth revision')
