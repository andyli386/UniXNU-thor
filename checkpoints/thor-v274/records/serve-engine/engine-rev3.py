#!/usr/bin/env python3
"""engine-rev3.py <tftp-engine.inc>: the third revision of the file service's engine, after the host test delivered packets
without the pump (exact anchors; a second run refuses).  What is queued goes at once everywhere: a refusal (it waited for the
next poll), a repeated block of a write (its acknowledgement again), the same request again (its answer again)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'static void tftpFlush(TftpTransfer &t, unsigned index);\n\n/* An error packet ends a transfer' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''/* A packet is ready: it goes at the next poll, and when it is not answered it goes again four times after its timeout. */
static void tftpQueue(''', '''/* A packet is ready: it goes at once (tftpFlush), and when it is not answered it goes again four times after its timeout. */
static void tftpQueue(''')
edit('''/* An error packet ends a transfer: the packet is sent once, then the transfer is let go. */
static void tftpRefuse(''', '''/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* An error packet ends a transfer: the packet goes at once, and the transfer is let go at the next poll. */
static void tftpRefuse(''')
edit('''    tftpQueue(t, 4 + sizeof text);
}
static void tftpData(''', '''    tftpQueue(t, 4 + sizeof text);
    tftpFlush(t, unsigned(&t - gTftp));
}
static void tftpData(''')
# the forward declaration that stood before the request goes (it is above, before the refusal)
edit('''/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* A read or a write request on the service's port. */''', '''/* A read or a write request on the service's port. */''')
edit('''            if (t.packetBytes) t.pending = true;
            return;''', '''            if (t.packetBytes) { t.pending = true; tftpFlush(t, unsigned(&t - gTftp)); }
            return;''')
edit('''        if (block == t.sequence) { t.pending = true; return; }      /* its block came again: our acknowledgement goes again */''',
     '''        if (block == t.sequence) { t.pending = true; tftpFlush(t, index); return; }   /* its block came again: our acknowledgement goes again, at once */''')
p.write_text(s)
print('engine: third revision')
