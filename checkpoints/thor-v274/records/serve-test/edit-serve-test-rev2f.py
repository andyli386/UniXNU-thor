#!/usr/bin/env python3
"""edit-serve-test-rev2f.py <test.cc>: the host test of the modem's file service, sixth step (exact anchors; a second run
refuses): after the engine's fifth revision, a client cannot hold a place by repeating one block or one acknowledgement.
  - a finished write is answered while its last block comes again, and is let go at the end of its four seconds all the same;
  - a reader that acknowledges the block before the last again every five seconds gets that block again, and the read is
    let go thirty seconds after the block that moved it (error 9);
  - a live write whose block comes again is kept by at most four repeats and let go at its time (error 9)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'retiredT1' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


edit('''        // a line when anything changed, none when nothing did
''', '''        // a finished write is not kept by its last block coming again: it is answered while its time runs (two timeouts
        // here: four seconds), and let go at the end of it all the same (a reading found that any packet gave a transfer
        // thirty seconds more, so a client could hold a place all day)
        settle();
        const unsigned retiredT1 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, kTftpPort, words({0, 2}, {"/readwrite/f6.txt", "octet"})));
        const uint32_t port60 = to(0x60) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port60 != 0, "a write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
        expect(to(0x60) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT1, "and ends with one short block");
        bool kept = true;
        for (unsigned i = 0; i < 3; ++i) {
            gNow += 1000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
            kept &= to(0x60) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT1;
        }
        expect(kept, "its last block coming again in the three seconds after is answered again, and the write keeps its place");
        gNow += 1500ull * 1000000ull;
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retiredT1 + 1, "and at the end of its four seconds its port is let go, the repeats notwithstanding");
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
        expect(gSent.empty(), "a repeat after that answers nothing");
        // a reader that acknowledges the block before the last again every five seconds gets that block again each time, and
        // the read is let go thirty seconds after the block that moved it
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, kTftpPort, words({0, 1}, {"/readwrite/f5.txt", "octet"})));
        const uint32_t port61 = to(0x61) && bodyIs(only(), data(1, vector<uint8_t>(big.begin(), big.begin() + 512))) ? only().srcPort : 0;
        expect(port61 != 0, "a read of a file of three blocks begins");
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(to(0x61) && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024))), "its second block goes with the acknowledgement of the first");
        const unsigned errorsT2 = gTftpErrors, retiredT2 = gTftpRetired;
        bool again61 = true;
        for (unsigned i = 0; i < 5; ++i) {
            gNow += 5000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
            again61 &= gSent.size() == 1 && to(0x61) && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024)));
        }
        expect(again61 && gTftpErrors == errorsT2 && gTftpRetired == retiredT2, "an acknowledgement of the block before the last coming again every five seconds brings that block again each time, and moves nothing");
        gNow += 5500ull * 1000000ull;
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(gSent.size() == 2 && gSent[0].body[1] == 3 && gSent[1].type == 6 && gTftpErrors == errorsT2 + 1 && gTftpLastError == 9 && gTftpRetired == retiredT2 + 1,
               "and thirty seconds after the block that moved it the read is let go (error 9) though its client kept acknowledging");
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(gSent.empty(), "a packet to its port after that answers nothing");
        // a live write whose block comes again: our acknowledgement was not heard, and at most four repeats keep it
        const unsigned errorsT4 = gTftpErrors, retiredT4 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, kTftpPort, words({0, 2}, {"/readwrite/f6.txt", "octet"})));
        const uint32_t port62 = to(0x62) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port62 != 0, "another write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(to(0x62) && bodyIs(only(), ack(1)), "its first block is acknowledged");
        bool held = true;
        for (unsigned i = 1; i <= 9; ++i) {                 // the same block again at 5, 10, ... 45 s: answered, still there
            gNow += 5000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
            held &= to(0x62) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT4;
        }
        expect(held, "a live write whose one block comes again every five seconds is answered each time and keeps its place to the forty-fifth second");
        gNow += 5000ull * 1000000ull;
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(gSent.size() == 2 && bodyIs(gSent[0], ack(1)) && gSent[1].type == 6 && gTftpErrors == errorsT4 + 1 && gTftpLastError == 9 && gTftpRetired == retiredT4 + 1,
               "and at the fiftieth second (thirty after the fourth repeat, the last that kept it) it is let go (error 9)");
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(gSent.empty(), "a repeat after that answers nothing");
        // a line when anything changed, none when nothing did
''')
p.write_text(s)
print('test edited: no place is held by repeats')
