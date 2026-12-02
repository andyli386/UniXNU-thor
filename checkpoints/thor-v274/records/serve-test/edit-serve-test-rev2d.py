#!/usr/bin/env python3
"""edit-serve-test-rev2d.py <test.cc>: the host test of the modem's file service, fourth step (exact anchors; a second run refuses).
  Since the engine's third revision a refusal goes with its request's arrival, and the pump of the same delivery lets the
  transfer's port go: the error packet, then DEL_CLIENT, where the test looked for the error and a DEL_CLIENT at the next poll."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'const auto refusedWith' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


def cut(a, b, new):
    """the text from a (inclusive) to b (exclusive) becomes new"""
    global s
    assert s.count(a) == 1 and s.count(b) == 1, (s.count(a), s.count(b), a[:70], b[:70])
    i, j = s.index(a), s.index(b)
    assert i < j
    s = s[:i] + new + s[j:]


edit('''        const auto said = [&](const char *want) {     // the last line logged is this one
''', '''        const auto refusedWith = [&](uint32_t port, unsigned error) {   // a refusal: the error from a transfer's port, then the letting go of that port
            return gSent.size() == 2 && gSent[0].type == 1 && gSent[0].srcNode == 1 && transferPort(gSent[0]) && gSent[0].dstNode == 0 && gSent[0].dstPort == port &&
                   bodyIs(gSent[0], words({0, 5, 0, error}, {"File unavailable"})) && gSent[1].type == 6 && gSent[1].srcPort == kControl &&
                   gSent[1].dstNode == 0 && gSent[1].dstPort == kControl && rd32(&gSent[1].body[0]) == 6 && rd32(&gSent[1].body[8]) == gSent[0].srcPort;
        };
        const auto said = [&](const char *want) {     // the last line logged is this one
''')
cut('''        unsigned errorsBefore = gTftpErrors;
        for (const auto &r : refusals) {
''', '''        expect(gTftpFirmware == 3, "the three requests for files of the firmware are counted apart");
''', '''        unsigned errorsBefore = gTftpErrors;
        for (const auto &r : refusals) {
            gSent.clear();
            deliver(packet(1, 0, 0x30, 1, kTftpPort, r.request));
            if (!refusedWith(0x30, r.error)) {
                printf("  %s: %zu packets", r.what, gSent.size());
                for (const auto &q : gSent) {
                    printf(" [a %s of type %u from %u:%#x to %u:%#x, %zu bytes: %u %u %u %u]", q.type == 1 ? "packet" : "command", q.type, q.srcNode, q.srcPort,
                           q.dstNode, q.dstPort, q.body.size(), q.body.size() > 0 ? q.body[0] : 0, q.body.size() > 1 ? q.body[1] : 0,
                           q.body.size() > 2 ? q.body[2] : 0, q.body.size() > 3 ? q.body[3] : 0);
                }
                printf("\\n");
            }
            expect(refusedWith(0x30, r.error), r.what);
            expect(gTftpErrors == errorsBefore + 1 && tftpFilesHeld() == 2 && gTftpHeld == 131072, "  counted, and nothing made for it");
            errorsBefore = gTftpErrors;
        }
        expect(true, "  and each refused transfer's port was let go by the poll of its own delivery");
''')
edit('''                if (!(to(0x40 + i) && bodyIs(only(), words({0, 5, 0, 2}, {"File unavailable"})))) printf("  the seventh: %zu packets\\n", gSent.size());
                expect(to(0x40 + i) && bodyIs(only(), words({0, 5, 0, 2}, {"File unavailable"})), "the ninth file is refused: the store is full (error 2)");''',
     '''                if (!refusedWith(0x40 + i, 2)) printf("  the ninth: %zu packets\\n", gSent.size());
                expect(refusedWith(0x40 + i, 2), "the ninth file is refused: the store is full (error 2), and its port let go");''')
edit('''                overflow = to(0x50) && bodyIs(only(), words({0, 5, 0, 3}, {"File unavailable"}));''',
     '''                overflow = refusedWith(0x50, 3);''')
p.write_text(s)
print('test edited: refusals end in their own delivery')
