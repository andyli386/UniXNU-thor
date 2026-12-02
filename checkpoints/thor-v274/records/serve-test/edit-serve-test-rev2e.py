#!/usr/bin/env python3
"""edit-serve-test-rev2e.py <test.cc>: the host test of the modem's file service, fifth step (exact anchors; a second run refuses).
  A write begins its file again (as tqftpserv's O_TRUNC does) only when it sends nothing is it told from a file written over:
  f3.txt held a byte, two writes that began and sent nothing leave it empty, and a read of it is one empty block.  (The
  fourth step's read of f1.txt, written over with three bytes, tells only that the new write replaces the old.)"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'readDoneEmpty' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


edit('''        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it were");
''', '''        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it were");
        // a write begins its file again, as tqftpserv's O_TRUNC does: f3.txt held a byte; the two writes that began and sent
        // nothing leave it empty, and a read of it is one empty block
        const unsigned readDoneEmpty = gTftpReadDone;
        gSent.clear();
        deliver(packet(1, 0, 0x2a, 1, kTftpPort, words({0, 1}, {"/readwrite/f3.txt", "octet"})));
        expect(to(0x2a) && bodyIs(only(), data(1, text(""))), "read back, the file that two begun writes left is empty: a write begins its file again, as tqftpserv's O_TRUNC does");
        expect(gSent.size() == 1 && gTftpReadDone == readDoneEmpty, "and the empty block is the read's first and last: it is not complete until it is acknowledged");
        gSent.clear();
        deliver(packet(1, 0, 0x2a, 1, kTftpTransfer, ack(1)));
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == kTftpTransfer && gTftpReadDone == readDoneEmpty + 1, "its acknowledgement completes the read and lets its port go");
''')
edit('''        // a write begins its file again, as tqftpserv's O_TRUNC does: f1.txt held 64 KiB; after three bytes of a new write it
        // holds three, and nothing of the old ones is read back
''', '''        // a file written again holds the new write only: f1.txt held 64 KiB; after three bytes it holds three
''')
edit('''read back, the file holds those three bytes and nothing of the 64 KiB it held: a write begins its file again");''',
     '''read back, the file holds the new write's three bytes, and nothing of the 64 KiB it held before");''')
p.write_text(s)
print('test edited: the file a begun write leaves')
