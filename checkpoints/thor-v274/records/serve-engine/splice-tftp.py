#!/usr/bin/env python3
"""splice-tftp.py <ThorMssServe.inc> <engine>: the TFTP engine of v274 in place of the probe of v273 (exact anchors; a second run
finds the engine's marks and does nothing)."""
import sys
from pathlib import Path

path = Path(sys.argv[1])
engine = Path(sys.argv[2]).read_text()
s = path.read_text()
if 'struct TftpTransfer {' in s:
    assert 'static void tftpPoll()' in s and 'tftpRequest(h[2], h[3], d + 32, h[5])' in s, 'half in place'
    print('in place')
    sys.exit(0)


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''constexpr uint32_t kTftpPort = 0x4006;   // v273: the file service of the modem (TFTP over QRTR), a probe
// v273: the TFTP service of linux-msm/tqftpserv is QRTR service 4096, instance 1: what a Linux phone runs for its modem
// beside rmtfs, and what the modem is never offered here.  The modem refuses to go online for want of its radio
// software's start (DMS error 52 with the parameter 1); on Linux that software gets its configuration files through
// that service (mcfg).  So it is announced, and every packet that comes to it is said in the log; nothing is served yet: a
// request is answered with an error packet, which ends it.
constexpr uint32_t kTftpService = 4096, kTftpInstance = 1;
unsigned gTftpRequests, gTftpLogged, gTftpReported;
''', '''constexpr uint32_t kTftpPort = 0x4006;   // v273: the file service of the modem (TFTP over QRTR); v274 serves it
// v273: the TFTP service of linux-msm/tqftpserv is QRTR service 4096, instance 1: what a Linux phone runs for its modem
// beside rmtfs, and what the modem was never offered here.  The modem refuses to go online for want of its radio
// software's start (DMS error 52 with the parameter 1); on Linux that software gets its configuration files through
// that service (mcfg).  v273 announced it as a probe and refused every request; on its first session the modem asked
// seven times (a write of /readwrite/server_check.txt).  v274 serves it: the engine is below, before receive().
constexpr uint32_t kTftpService = 4096, kTftpInstance = 1;
''')
edit('''    IOLog("THOR SERVE V273: tftp announced=%u service=%u instance=%u port=%#x (a probe: a request is said and refused)\\n",
          unsigned(c), kTftpService, kTftpInstance, kTftpPort);
''', '''    IOLog("THOR SERVE V274: tftp announced=%u service=%u instance=%u port=%#x (served: files of /readwrite are kept in memory; "
          "/readonly is answered not found)\\n", unsigned(c), kTftpService, kTftpInstance, kTftpPort);
''')
a = s.index('/* v273: a packet to the file service.  TFTP numbers are big-endian')
b = s.index('static void receive(void *, QcomGlinkChannel *, const uint8_t *d, uint32_t n)')
s = s[:a] + engine + s[b:]
edit('''        if (h[7] == kTftpPort) { tftpHandle(h[2], h[3], d + 32, h[5]); return; }            // v273
''', '''        if (h[7] == kTftpPort) { tftpRequest(h[2], h[3], d + 32, h[5]); return; }         // v273, v274
        if (h[7] >= kTftpTransfer && h[7] < kTftpTransfer + kTftpSessions) {                // v274: the port of a transfer
            tftpIncoming(h[7] - kTftpTransfer, h[2], h[3], d + 32, h[5]);
            return;
        }
''')
edit('''            gOnlineAsks = 0; gOnlineSeen = false; gNextOnline = 0;
''', '''            gOnlineAsks = 0; gOnlineSeen = false; gNextOnline = 0;
            tftpReset();   // v274: the modem's node went: no transfer lives (the files of the store stay)
''')
edit('''static void pump()
{
    flush();
''', '''static void pump()
{
    flush();
    tftpPoll();   // v274: the packets of the file service's transfers
''')
edit('''            if (gTftpRequests != gTftpReported) {   // v273: how many packets came to the file service
                gTftpReported = gTftpRequests;
                IOLog("THOR SERVE V273: t=%llums tftp requests=%u\\n", (unsigned long long)ms, gTftpRequests);
            }
''', '''            tftpReport(ms);   // v274: the file service, when anything changed
''')
edit('''    IOLog("THOR SERVE V273: final tftp requests=%u\\n", gTftpRequests);
    rfsTeardown();
''', '''    IOLog("THOR SERVE V274: final tftp requests=%u reads=%u done=%u writes=%u done=%u firmware=%u errors=%u dropped=%u again=%u\\n",
          gTftpRequests, gTftpReads, gTftpReadDone, gTftpWrites, gTftpWriteDone, gTftpFirmware, gTftpErrors, gTftpDropped, gTftpAgain);
    tftpTeardown();
    rfsTeardown();
''')
path.write_text(s)
print('engine spliced')
