#!/usr/bin/env python3
"""edit-serve-test-rev2b.py <test.cc>: the second revision of the modem server's host test, mended after its first run (exact
anchors; a second run refuses).
  - the block of the same client's next file and of two writers of one file is moved to the end of the group: where it stood it
    rewrote nv_log.txt with three bytes (the sought read that follows was refused for its place beyond the file, rightly) and
    its two new files changed the counts of the store for all that followed; at the end it writes files the store already has;
  - what is queued goes at once (C3): the answer to the next request goes first, and the finished transfer's DEL_CLIENT follows
    in the same pump; the sought read's first block comes with the acknowledgement of block 0 and its last with that of block 1."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'retiredQuiet0' in s and 'retiredEnd' not in s, 'not as left by edit-serve-test-rev2.py, or in place'


def cut(a, b, keep_b=True):
    global s
    assert s.count(a) == 1 and s.count(b) == 1, (s.count(a), s.count(b), a[:70], b[:70])
    i, j = s.index(a), s.index(b)
    assert i < j
    s = s[:i] + (s[j:] if keep_b else s[j + len(b):])


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


# 1. the block goes from where it stood (after the read-back of nv_log.txt, before the sought read)
cut('''        // a write said its last word and keeps its place four seconds: its client asks for another file from the same
''', '''        // a read may be given a seek and a size to read: blocks from the fifth byte on, two of them
''')

# 2. the sought read: a block of 512 comes with the acknowledgement of block 0, the last (488 bytes) with that of block 1;
#    the transfer is let go in the same pump, and the acknowledgement of block 2 answers nothing
cut('''        const uint32_t port24 = only().srcPort;
''', '''        // what is refused, and with which error: 1 not found, 2 outside the store, 4 not a request this service takes, 8 an option
''')
edit('''        // what is refused, and with which error: 1 not found, 2 outside the store, 4 not a request this service takes, 8 an option
''', '''        const uint32_t port24 = only().srcPort;
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(0)));
        const bool firstSought = to(0x24) && only().body[1] == 3 && only().body[3] == 1 && bodyIs(only(), data(1, vector<uint8_t>(big.begin() + 5, big.begin() + 517)));
        if (!firstSought) printf("  the sought read, first block: %zu packets\\n", gSent.size());
        expect(firstSought, "the acknowledgement of block 0 brings the first block at once: the data begins at the fifth byte (512 of the thousand asked for)");
        const unsigned readDone24 = gTftpReadDone, retired24 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(1)));
        const bool lastSought = to(0x24) && only().body[1] == 3 && only().body[3] == 2 && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 517, big.begin() + 1005))) &&
                                gTftpReadDone == readDone24 && gTftpRetired == retired24;
        if (!lastSought) printf("  the sought read, last block: %zu packets\\n", gSent.size());
        expect(lastSought, "and the acknowledgement of block 1 brings the last block at once (488 bytes); the read is not complete until it is acknowledged");
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(2)));
        const bool readEnded = gSent.size() == 1 && only().type == 6 && only().srcPort == kControl && rd32(&only().body[0]) == 6 && rd32(&only().body[4]) == 1 &&
                               rd32(&only().body[8]) == port24 && gTftpReadDone == readDone24 + 1 && gTftpRetired == retired24 + 1;
        expect(readEnded && gTftpReadBytes == 3504, "1000 bytes read: 3504 in three files' reads; the read is complete and its port let go in the same pump");
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(2)));
        expect(gSent.empty(), "and the last block's acknowledgement again answers nothing: the transfer is gone");
        // what is refused, and with which error: 1 not found, 2 outside the store, 4 not a request this service takes, 8 an option
''')

# 3. the block at the end of the group (the store is full there: files it already has are written again)
edit('''        expect(overflow, "the hundred and twenty-ninth block of 512 bytes is past the file: refused (error 3)");
        settle();
''', '''        expect(overflow, "the hundred and twenty-ninth block of 512 bytes is past the file: refused (error 3)");
        settle();
        // a write said its last word and keeps its place (two timeouts): its client asks for another file from the same
        // port; the answer goes first, from another port, and the finished transfer's port is let go after it (a repeat of
        // the old last block cannot then be taken for the new file's first)
        const unsigned retiredEnd = gTftpRetired, errorsEnd = gTftpErrors, writeDoneEnd = gTftpWriteDone;
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/f2.txt", "octet"})));
        const uint32_t portFirst = to(0x22) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(portFirst != 0, "a write begins from the first transfer's port");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portFirst, data(1, text("one"))));
        expect(to(0x22) && bodyIs(only(), ack(1)) && gTftpWriteDone == writeDoneEnd + 1 && gTftpRetired == retiredEnd,
               "and is complete with one block: its acknowledgement goes at once, and the finished transfer keeps its place");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/f4.txt", "octet"})));
        const bool nextPort = gSent.size() == 2 && gSent[0].type == 1 && gSent[0].srcNode == 1 && gSent[0].srcPort != portFirst &&
                              transferPort(gSent[0]) && gSent[0].dstNode == 0 && gSent[0].dstPort == 0x22 && bodyIs(gSent[0], ack(0)) &&
                              gSent[1].type == 6 && gSent[1].srcPort == kControl && gSent[1].dstNode == 0 && gSent[1].dstPort == kControl &&
                              rd32(&gSent[1].body[0]) == 6 && rd32(&gSent[1].body[4]) == 1 && rd32(&gSent[1].body[8]) == portFirst &&
                              gTftpRetired == retiredEnd + 1;
        if (!nextPort) printf("  the same client's next file: %zu packets\\n", gSent.size());
        expect(nextPort, "the same client asks for another file from the same port: its answer goes first, from another port, and the finished transfer's port is let go after it");
        const uint32_t portNext = gSent.size() > 0 ? gSent[0].srcPort : 0;
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portFirst, data(1, text("one"))));
        expect(gSent.empty(), "a repeat of the old last block on the old port answers nothing");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portNext, data(1, text("three"))));
        expect(to(0x22) && bodyIs(only(), ack(1)) && gTftpWriteDone == writeDoneEnd + 2, "the new file takes its own first block, not the old one's last");
        // two clients may write one file at once, as tqftpserv lets them: the second is answered, not refused
        settle();
        expect(gTftpErrors == errorsEnd, "the finished transfers came to the end of their time without an error");
        gSent.clear();
        deliver(packet(1, 0, 0x2b, 1, kTftpPort, words({0, 2}, {"/readwrite/f3.txt", "octet"})));
        const uint32_t port2b = to(0x2b) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port2b != 0, "a write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x2c, 1, kTftpPort, words({0, 2}, {"/readwrite/f3.txt", "octet"})));
        expect(to(0x2c) && only().srcPort != port2b && bodyIs(only(), ack(0)) && gTftpErrors == errorsEnd,
               "a second client asks to write the same file while the first has not begun: it is answered from another port, not refused");
        settle();
        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it was");
''')
p.write_text(s)
print('test edited: the block at the end, the sought read in two steps')
