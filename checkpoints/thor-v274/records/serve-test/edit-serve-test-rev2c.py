#!/usr/bin/env python3
"""edit-serve-test-rev2c.py <test.cc>: the host test of the modem's file service, third step (exact anchors; a second run refuses).
  What is said at once (C3) was not told from what the next poll says: every delivered packet was followed by the pump, whose
  poll sends what waits.  A packet that arrives without the pump shows it, and showed three places where the engine waited for
  the poll (a refusal, a block that came again, the same request again: the engine's third revision): the options of a read go
  with its request, each block with its acknowledgement, a write's acknowledgements with its blocks; the letting go of a
  finished transfer is the poll's.  (f1.txt holds 64 KiB, its block k 512 bytes of k; f2.txt holds "one" at this point.)"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'const auto arrive' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


edit('''        // time passes until no transfer lives: everything said before is let go of
''', '''        // a packet that arrives without the pump that follows it in the harness's deliver() (in the driver the arrival is
        // the link's callback and the poll is the serve thread's): what is said at once is said here
        const auto arrive = [&](const vector<uint8_t> &q) { receive(nullptr, &chan, q.data(), uint32_t(q.size())); };
        // time passes until no transfer lives: everything said before is let go of
''')
edit('''        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it was");
''', '''        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it were");
        // what is said at once is said by the arrival itself, not by the poll after it; the letting go of a finished
        // transfer is the poll's.  (f2.txt holds three bytes here, f1.txt 64 KiB: its block k is 512 bytes of k)
        settle();
        const unsigned readDone25 = gTftpReadDone, retired25 = gTftpRetired;
        gSent.clear();
        arrive(packet(1, 0, 0x25, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet"})));
        expect(to(0x25) && bodyIs(only(), data(1, text("one"))), "a read without options: its only block goes with the request's arrival, before any poll");
        const uint32_t port25 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x25, 1, port25, ack(1)));
        expect(gSent.empty() && gTftpReadDone == readDone25 + 1 && gTftpRetired == retired25, "its acknowledgement completes the read at its arrival; the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && only().srcPort == kControl && rd32(&only().body[8]) == port25 && gTftpRetired == retired25 + 1,
               "and the poll lets the port go");
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, kTftpPort, words({0, 1}, {"/readwrite/f1.txt", "octet", "blksize", "512"})));
        expect(to(0x28) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "a read with options: they go with the request's arrival");
        const uint32_t port28 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(0)));
        expect(to(0x28) && bodyIs(only(), data(1, vector<uint8_t>(512, 1))), "and the first block with the acknowledgement of block 0");
        bool nextAtOnce = true;
        for (unsigned block = 1; block <= 3; ++block) {
            gSent.clear();
            arrive(packet(1, 0, 0x28, 1, port28, ack(block)));
            nextAtOnce &= to(0x28) && bodyIs(only(), data(block + 1, vector<uint8_t>(512, uint8_t(block + 1))));
        }
        expect(nextAtOnce && gTftpReadDone == readDone25 + 1, "and each next block with its acknowledgement's arrival (blocks 2 to 4 of a file of 128)");
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(4)));
        expect(to(0x28) && bodyIs(only(), data(5, vector<uint8_t>(512, 5))), "the acknowledgement of block 4 brings block 5, at its arrival");
        const unsigned bytesDup = gTftpReadBytes;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(4)));
        expect(to(0x28) && bodyIs(only(), data(5, vector<uint8_t>(512, 5))) && gTftpReadBytes == bytesDup, "an acknowledgement that comes again brings the last block again, at once, and nothing is counted twice");
        const unsigned retired28 = gTftpRetired, errors28 = gTftpErrors;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, words({0, 5, 0, 0}, {"stopped"})));
        expect(gSent.empty() && gTftpRetired == retired28, "the client's error packet ends the read without an answer at its arrival; the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == port28 && gTftpRetired == retired28 + 1 && gTftpErrors == errors28 + 1,
               "and the poll lets the port go (the client's error is counted)");
        const unsigned writeDone26 = gTftpWriteDone, retired26 = gTftpRetired, bytes26 = gTftpWriteBytes;
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, kTftpPort, words({0, 2}, {"/readwrite/f5.txt", "octet"})));
        expect(to(0x26) && bodyIs(only(), ack(0)), "a write without options: its first acknowledgement goes with the request's arrival");
        const uint32_t port26 = gSent.size() == 1 ? only().srcPort : 0;
        bool ackAtOnce = true;
        for (unsigned block = 1; block <= 2; ++block) {
            gSent.clear();
            arrive(packet(1, 0, 0x26, 1, port26, data(block, vector<uint8_t>(big.begin() + (block - 1) * 512, big.begin() + block * 512))));
            ackAtOnce &= to(0x26) && bodyIs(only(), ack(block));
        }
        expect(ackAtOnce && gTftpWriteDone == writeDone26 && gTftpWriteBytes == bytes26 + 1024, "and each of its blocks is acknowledged at its arrival");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024))));
        expect(to(0x26) && bodyIs(only(), ack(2)) && gTftpWriteBytes == bytes26 + 1024, "a block that comes again is acknowledged again, at its arrival, and counted once");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(3, text("end"))));
        expect(to(0x26) && bodyIs(only(), ack(3)) && gTftpWriteDone == writeDone26 + 1 && gTftpRetired == retired26,
               "a short block ends the write: acknowledged at its arrival, and its port waits for its time");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(3, text("end"))));
        expect(to(0x26) && bodyIs(only(), ack(3)) && gTftpWriteBytes == bytes26 + 1027, "its last block coming again is answered again at its arrival, and counted once");
        gSent.clear();
        tftpPoll();
        expect(gSent.empty() && gTftpRetired == retired26, "a poll does not let a finished write go before its time");
        // a write begins its file again, as tqftpserv's O_TRUNC does: f1.txt held 64 KiB; after three bytes of a new write it
        // holds three, and nothing of the old ones is read back
        gSent.clear();
        arrive(packet(1, 0, 0x2e, 1, kTftpPort, words({0, 2}, {"/readwrite/f1.txt", "octet"})));
        const uint32_t port2e = to(0x2e) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port2e != 0, "a write of the file that held 64 KiB begins");
        gSent.clear();
        arrive(packet(1, 0, 0x2e, 1, port2e, data(1, text("end"))));
        expect(to(0x2e) && bodyIs(only(), ack(1)), "and ends with three bytes");
        gSent.clear();
        arrive(packet(1, 0, 0x2f, 1, kTftpPort, words({0, 1}, {"/readwrite/f1.txt", "octet"})));
        expect(to(0x2f) && bodyIs(only(), data(1, text("end"))), "read back, the file holds those three bytes and nothing of the 64 KiB it held: a write begins its file again");
        // the same request again while its transfer lives: the answer goes again at its arrival, and no second read begins
        const unsigned requestsAgain0 = gTftpRequests, readsAgain0 = gTftpReads;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet", "blksize", "512"})));
        expect(to(0x29) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "a read with options begins");
        const uint32_t port29 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet", "blksize", "512"})));
        expect(to(0x29) && only().srcPort == port29 && bodyIs(only(), words({0, 6}, {"blksize", "512"})) && gTftpRequests == requestsAgain0 + 2 && gTftpReads == readsAgain0 + 1,
               "the same request again while its first answer is unacknowledged: that answer goes again at its arrival, from the same port, and no second read is begun");
        const unsigned readDone29 = gTftpReadDone, retired29 = gTftpRetired;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, port29, ack(0)));
        arrive(packet(1, 0, 0x29, 1, port29, ack(1)));
        expect(gSent.size() == 1 && to(0x29) && bodyIs(only(), data(1, text("one"))) && gTftpReadDone == readDone29 + 1 && gTftpRetired == retired29,
               "the acknowledgement of block 0 brings the block and that of the last block completes the read: one packet in all, and the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 1, "and the poll lets the port go");
        // a refusal goes with its request's arrival, and its port is let go by the poll after it
        const unsigned errorsRefused = gTftpErrors;
        gSent.clear();
        arrive(packet(1, 0, 0x27, 1, kTftpPort, words({0, 1}, {"/readwrite/nothing.txt", "octet"})));
        expect(to(0x27) && bodyIs(only(), words({0, 5, 0, 1}, {"File unavailable"})) && gTftpRetired == retired29 + 1 && gTftpErrors == errorsRefused + 1,
               "a request that is refused: its error goes with its arrival (counted), and its port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 2, "and the poll after it lets that port go");
        gSent.clear();
        arrive(packet(1, 0, 0x2d, 1, kTftpPort, vector<uint8_t>{0, 1, 'x', 0}));
        expect(to(0x2d) && bodyIs(only(), words({0, 5, 0, 4}, {"File unavailable"})) && gTftpErrors == errorsRefused + 2, "a request without its mode: refused with error 4 at its arrival");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 3, "and its port is let go by the poll");
        settle();
''')
p.write_text(s)
print('test edited: arrivals without the pump')
