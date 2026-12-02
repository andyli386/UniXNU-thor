#!/usr/bin/env python3
"""engine-rev2.py <tftp-engine.inc>: the second revision of the file service's engine, after an independent review (exact
anchors; a second run refuses).
  C1  blocks of 512 bytes (the largest packet this service had sent on the phone's link was 416; a block needs a receiving
      intent of its size on the modem's side);
  C2  a new request from the port of a transfer that said its last word retires that one instead of releasing it at once, so
      the new transfer speaks from another port;
  C3  what is queued goes at once (not at the next poll): a client that bursts is not kept waiting for a retransmission;
  C4  a finished transfer that comes to the end of its grace is no error; the change test of the report is not cut;
  and two ways of tqftpserv: two clients may write one file at once (no refusal), and a write under the directories of
      the firmware is an access violation (error 2), not "not found"."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'static void tftpFlush(TftpTransfer &t, unsigned index)' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit(''' * own (0x4010 to 0x4013), which is let go with DEL_CLIENT when the transfer ends.  A block is 1024 bytes at most and
 * one block is in flight at a time (wsize 1); what is not answered within its timeout goes again, four times.''',
     ''' * own (0x4010 to 0x4013), which is let go with DEL_CLIENT when the transfer ends.  A block is 512 bytes at most (TFTP's
 * own size: the largest packet this service had sent on the phone's link was 416 bytes, and a block needs a receiving
 * intent of its size on the modem's side) and one block is in flight at a time (wsize 1); what is not answered within
 * its timeout goes again, four times.  Two clients may write one file at once, as tqftpserv lets them.''')
edit('''constexpr unsigned kTftpSessions = 4, kTftpBlock = 1024, kTftpPacket = kTftpBlock + 4, kTftpPath = 96;''',
     '''constexpr unsigned kTftpSessions = 4, kTftpBlock = 512, kTftpPacket = kTftpBlock + 4, kTftpPath = 96;''')
edit('''constexpr int kErrNoEntry = 2, kErrBusy = 16;''', '''constexpr int kErrNoEntry = 2;''')
edit('''    for (const auto &other : gTftp) {
        if (other.used && &other != &t && other.file == at && at >= 0) return kErrBusy;
    }
''', '')
edit('''        tftpRefuse(t, error == kErrNoEntry ? 1 : error == kErrTooBig ? 3 : error == kErrBusy ? 6 : 2,
                   error == kErrNoEntry ? "no such file" : error == kErrTooBig ? "more than a file of the store holds" :
                   error == kErrBusy ? "another transfer holds the file" : "the store has no room");''',
     '''        tftpRefuse(t, error == kErrNoEntry ? 1 : error == kErrTooBig ? 3 : 2,
                   error == kErrNoEntry ? "no such file" : error == kErrTooBig ? "more than a file of the store holds" : "the store has no room");''')
edit('''    if (kind == 0) { ++gTftpFirmware; tftpRefuse(t, 1, "a file of the firmware: none is served yet"); return; }''',
     '''    if (kind == 0) {
        ++gTftpFirmware;
        tftpRefuse(t, t.write ? 2 : 1, t.write ? "a write under the directories of the firmware, which are not served" : "a file of the firmware: none is served yet");
        return;
    }''')
edit('''    /* the client asks again for what it asked: its request or our first answer was lost, and that answer goes again;
     * a client that asks for the next file from the port of a transfer that said its last word frees that one */
    for (auto &t : gTftp) {
        if (t.used && !t.retiring && t.node == srcNode && t.port == srcPort) {
            if (t.done) {
                tftpRelease(t);
                break;
            }
            if (t.packetBytes) t.pending = true;
            return;
        }
    }''', '''    /* the client asks again for what it asked: its request or our first answer was lost, and that answer goes again;
     * a client that asks for the next file from the port of a transfer that said its last word ends that one: it is let go
     * at the next poll, after this answer, and the new transfer speaks from another port (a repeat of the old transfer's
     * last block cannot then be taken for the new file's first) */
    for (auto &t : gTftp) {
        if (t.used && !t.retiring && t.node == srcNode && t.port == srcPort) {
            if (t.done) {
                t.retiring = true;
                break;
            }
            if (t.packetBytes) t.pending = true;
            return;
        }
    }''')
edit('''    } else {
        t.sequence = 1;
        tftpData(t);
    }
}
/* The transfer is over: its port is let go before the modem (DEL_CLIENT), and its place is free. */''',
     '''    } else {
        t.sequence = 1;
        tftpData(t);
    }
    tftpFlush(t, unsigned(slot));
}

/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* The transfer is over: its port is let go before the modem (DEL_CLIENT), and its place is free. */''')
edit('''/* A packet to the port of a transfer: its acknowledgement or its data. */
static void tftpIncoming(unsigned index, uint32_t srcNode, uint32_t srcPort, const uint8_t *q, uint32_t n)
{''', '''/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index)
{
    if (!t.pending) return;
    if (!tftpSend(t, index)) { ++gTftpAgain; return; }
    t.pending = false;
    t.deadline = tftpNow() + t.timeout;
    /* it lives at least its timeout and five seconds past its word; a refused request is let go at once, and a
     * transfer that said its last word lives two timeouts more, for a repeat of the client's last block */
    if (t.life < t.deadline + 5000) t.life = t.deadline + 5000;
    if (t.error) t.retiring = true;
    else if (t.done) t.life = t.deadline + t.timeout;
}

/* A packet to the port of a transfer: its acknowledgement or its data. */
static void tftpIncoming(unsigned index, uint32_t srcNode, uint32_t srcPort, const uint8_t *q, uint32_t n)
{''')
edit('''            t.oack = false;
            tftpData(t);
            return;
        }''', '''            t.oack = false;
            tftpData(t);
            tftpFlush(t, index);
            return;
        }''')
edit('''            if (t.terminal) { ++gTftpReadDone; t.retiring = true; }
            else { ++t.sequence; tftpData(t); }
        }''', '''            if (t.terminal) { ++gTftpReadDone; t.retiring = true; }
            else { ++t.sequence; tftpData(t); }
            tftpFlush(t, index);
        }''')
edit('''        tftpPut16(t.packet, 4);
        tftpPut16(t.packet + 2, block);
        tftpQueue(t, 4);
        if (length < t.block) { t.done = true; ++gTftpWriteDone; }
    }
}''', '''        tftpPut16(t.packet, 4);
        tftpPut16(t.packet + 2, block);
        tftpQueue(t, 4);
        if (length < t.block) { t.done = true; ++gTftpWriteDone; }
        /* said at once: the client's next block is taken before it is looked for again */
        tftpFlush(t, index);
    }
}''')
a = s.index('static void tftpPoll()\n{')
b = s.index('static void tftpReset()')
s = s[:a] + '''static void tftpPoll()
{
    const uint64_t now = tftpNow();
    for (unsigned i = 0; i < kTftpSessions; ++i) {
        TftpTransfer &t = gTftp[i];
        if (!t.used) continue;
        if (t.retiring) { tftpRelease(t); continue; }
        /* a transfer that said its last word is no failure when its time comes (it was counted as an error) */
        if (now >= t.life) { if (!t.done) { ++gTftpErrors; gTftpLastError = 9; } tftpRelease(t); continue; }
        /* a transfer that said its last word sends nothing more of itself: only a repeat of the client's block is answered */
        if (!t.done && !t.pending && now >= t.deadline) {
            if (++t.tries >= kTftpTries) { ++gTftpErrors; gTftpLastError = 10; tftpRelease(t); continue; }
            t.pending = true;
        }
        tftpFlush(t, i);
    }
}
''' + s[b:]
edit('''    gTftpReported[1] = uint32_t(gTftpReadBytes + gTftpWriteBytes);''', '''    gTftpReported[1] = gTftpReadBytes + gTftpWriteBytes;''')
p.write_text(s)
print('engine: second revision')
