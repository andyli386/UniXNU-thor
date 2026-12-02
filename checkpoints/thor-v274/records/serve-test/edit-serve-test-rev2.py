#!/usr/bin/env python3
"""edit-serve-test-rev2.py <test.cc>: group [9] of the modem server's host test for the second revision of the engine (exact
anchors; a second run refuses).  Blocks of 512; a write under the firmware is an access violation; five attempts are counted
while the link cannot take a packet; a new request from the same client's port retires the finished transfer and speaks from
another port; two clients may write one file at once; the end of a finished transfer's grace is no error."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'retires the finished one' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


SETTLE = '''        // time passes until no transfer lives: everything said before is let go of
        const auto settle = [&]() {
            gSent.clear();
            for (unsigned i = 0; i < 200; ++i) {
                bool live = false;
                for (const auto &t : gTftp) live |= t.used;
                if (!live) return;
                gNow += 1000ull * 1000000ull;
                tftpPoll();
            }
            gSent.clear();
        };
'''
# the helper is defined once, near the top of the group; the later definition (the same text) goes
edit('''        bool announced = false;
        for (const auto &l : gLogs) announced''', SETTLE + '''        bool announced = false;
        for (const auto &l : gLogs) announced''')
edit(SETTLE + '''        settle();
        const unsigned retiredQuiet = gTftpRetired, errorsQuiet = gTftpErrors;''', '''        settle();
        const unsigned retiredQuiet = gTftpRetired, errorsQuiet = gTftpErrors;''')

# 1. blocks of 512: the tokens of the expectations
for old, new in (('{"blksize", "1024", "timeoutms", "5000", "wsize", "1"}', '{"blksize", "512", "timeoutms", "5000", "wsize", "1"}'),
                 ('(block 1024, timeout 5000 ms, window 1)', '(block 512: the block is not above 512; timeout 5000 ms; window 1)'),
                 ('options 0xb; block 1024)', 'options 0xb; block 512)'),
                 ('{"blksize", "1024", "timeoutms", "5000"}', '{"blksize", "512", "timeoutms", "5000"}'),
                 ('{"a write under the firmware\'s directories", 1, ', '{"a write under the firmware\'s directories", 2, '),
                 ('againBefore + 4, "four attempts while the link cannot take a packet are counted")',
                  'againBefore + 5, "five attempts while the link cannot take a packet are counted (the first at the request itself)")'),
                 ('expect(to(0x50) && bodyIs(only(), words({0, 6}, {"blksize", "1024"})), "an existing file is written again, with its block size");',
                  'expect(to(0x50) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "an existing file is written again, with a block size asked above 512 and taken as 512");'),
                 ('for (unsigned block = 1; block <= 65 && overflow; ++block) {', 'for (unsigned block = 1; block <= 129 && overflow; ++block) {'),
                 ('deliver(packet(1, 0, 0x50, 1, port50, data(block, vector<uint8_t>(1024, uint8_t(block)))));',
                  'deliver(packet(1, 0, 0x50, 1, port50, data(block, vector<uint8_t>(512, uint8_t(block)))));'),
                 ('            if (block < 65) {', '            if (block < 129) {'),
                 ('expect(overflow, "the sixty-fifth block of 1024 bytes is past the file: refused (error 3)");',
                  'expect(overflow, "the hundred and twenty-ninth block of 512 bytes is past the file: refused (error 3)");')):
    edit(old, new)
# 2. after the read-back of nv_log.txt: the same client's next file, and two writers of one file
edit('''        expect(gTftpReadDone == 2 && gTftpReadBytes == 2504 && gSent.size() == 1 && only().type == 6, "the last block acknowledged: 2504 bytes read in two files");
''', '''        expect(gTftpReadDone == 2 && gTftpReadBytes == 2504 && gSent.size() == 1 && only().type == 6, "the last block acknowledged: 2504 bytes read in two files");
        // a write said its last word and keeps its place four seconds: its client asks for another file from the same
        // port; that transfer is let go at the next poll, and the new one speaks from another port (a repeat of the old last
        // block cannot then be taken for the new file's first)
        settle();
        const unsigned retiredQuiet0 = gTftpRetired, errorsQuiet0 = gTftpErrors;
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/nv_log.txt", "octet"})));
        expect(to(0x22) && only().srcPort == kTftpTransfer, "a write begins from the first transfer's port");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpTransfer, data(1, text("one"))));
        expect(to(0x22) && bodyIs(only(), ack(1)) && gTftpWriteDone == 3 && gTftpRetired == retiredQuiet0,
               "and is complete with one block: the acknowledgement goes at once, and the finished transfer keeps its place");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/third.txt", "octet"})));
        expect(to(0x22) && only().srcPort == kTftpTransfer + 1 && bodyIs(only(), ack(0)) && gTftpRetired == retiredQuiet0,
               "the same client asks for another file from the same port: the new transfer speaks from another port, and the old one is still there");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == kTftpTransfer && gTftpRetired == retiredQuiet0 + 1,
               "and at the next poll the finished transfer's port is let go (DEL_CLIENT for the first port only)");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpTransfer, data(1, text("one"))));
        expect(gSent.empty(), "a repeat of the old last block on the old port answers nothing");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpTransfer + 1, data(1, text("three"))));
        expect(to(0x22) && bodyIs(only(), ack(1)), "the new file takes its own first block");
        // two clients may write one file at once, as tqftpserv lets them
        settle();
        expect(gTftpErrors == errorsQuiet0, "the finished transfers came to the end of their time without an error");
        gSent.clear();
        deliver(packet(1, 0, 0x2b, 1, kTftpPort, words({0, 2}, {"/readwrite/fourth.txt", "octet"})));
        const uint32_t port2b = to(0x2b) ? only().srcPort : 0;
        expect(port2b != 0 && bodyIs(only(), ack(0)), "a write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x2c, 1, kTftpPort, words({0, 2}, {"/readwrite/fourth.txt", "octet"})));
        expect(to(0x2c) && only().srcPort != port2b && bodyIs(only(), ack(0)) && gTftpErrors == errorsQuiet0,
               "a second client asks to write the same file while the first has not begun: it is answered from another port, not refused");
        settle();
        expect(gTftpErrors == errorsQuiet0 + 2, "and the two unfinished writes are let go at the end of their time: two errors, no more");
''')
# 3. the sought read: the block asked (600) is above 512
edit('''        expect(to(0x24) && bodyIs(only(), words({0, 6}, {"blksize", "600", "rsize", "1000", "seek", "5"})),
               "a read with a block size, a place and a size to read is answered with them as taken");''',
     '''        expect(to(0x24) && bodyIs(only(), words({0, 6}, {"blksize", "512", "rsize", "1000", "seek", "5"})),
               "a read with a block size above 512, a place and a size to read is answered with them as taken (the block 512)");''')
edit('''        const bool sought = to(0x24) && only().body[1] == 3 && only().body[3] == 2 && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 605, big.begin() + 1005)));
        if (!sought) printf("  the sought read: %zu packets\\n", gSent.size());
        expect(sought, "the data begins at the fifth byte: the second block is the last of the thousand asked for (400 bytes)");''',
     '''        const bool firstSought = to(0x24) && only().body[1] == 3 && only().body[3] == 1 && bodyIs(only(), data(1, vector<uint8_t>(big.begin() + 5, big.begin() + 517)));
        if (!firstSought) printf("  the sought read, first block: %zu packets\\n", gSent.size());
        expect(firstSought, "the data begins at the fifth byte: the first block is 512 of the thousand asked for");
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(1)));
        const bool sought = to(0x24) && only().body[1] == 3 && only().body[3] == 2 && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 517, big.begin() + 1005)));
        if (!sought) printf("  the sought read, second block: %zu packets\\n", gSent.size());
        expect(sought, "and the second block is the last of the thousand asked for (488 bytes)");''')
p.write_text(s)
print('test edited')
