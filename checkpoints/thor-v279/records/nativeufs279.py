#!/usr/bin/env python3
"""nativeufs279.py <PongUfsTransport.cpp>: the modem's files read by path at run time, for the modem's file service (exact anchors;
a second run refuses).  The reader lives in the new header ThorModemFiles.h; this file includes it, and appends its two
functions where the FAT helpers and the preflight's admission are in view."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'thor_modem_file_size' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''#include "ModemFirmwareAccess.h"
''', '''#include "ModemFirmwareAccess.h"
#include "ThorModemFiles.h"     /* v279: the modem's files read by path (a header of its own: see its top) */
#include "ThorModemFiles.inc"   /* v279: the two functions (the FAT helpers and the admission are in view) */
''')
p.write_text(s)
print('PongUfsTransport: the header included')
