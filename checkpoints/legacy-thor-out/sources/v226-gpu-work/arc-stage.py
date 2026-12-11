from pathlib import Path
import difflib
w=Path(__file__).resolve().parent
p=w.parent/'v226-pas1-work/device/drivers/PongPower'
o=(w.parent/'v225-unified/device/drivers/PongPower/ThorActiveTcs.h').read_text();s=o
def rep(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
rep('        selected = -1;', '''        return transfer(io,address,value,nullptr);
    }

    template<class Io>
    const char *transfer(Io &io, uint32_t address, uint32_t value, uint32_t *response)
    {
        selected = -1;''')
rep('io.write(b + 0x30, 0x10108); // 8 bytes, WRITE and response requested','io.write(b + 0x30, response ? 0x108 : 0x10108); // length 8, response requested; only writes set bit 16')
rep('        io.write(b + 0x38, value);','        if (!response) io.write(b + 0x38, value);')
rep('else if (progressed || (io.read(irqStatus) & bit)) {','''else if ((!response && progressed) || (io.read(irqStatus) & bit)) {
                // An ARC baseline must come from this read's IRQ and completed
                // command. Capture slot zero before retiring it, and publish
                // nothing to the caller until retirement also succeeds.
                const uint32_t word = response ? io.read(b + 0x40) : 0;''')
rep('                retained = false;','                retained = false;\n                if (response) *response = word;')
f='drivers/PongPower/ThorActiveTcs.h'
(w/'arc-format.patch').write_text(''.join(difflib.unified_diff(o.splitlines(True),s.splitlines(True),'a/'+f,'b/'+f)))
d=w/'arc-read';d.mkdir(exist_ok=True);(d/'ThorActiveTcs.h').write_text(s)
h='''// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "ThorActiveTcs.h"

// Called under the same powerLock, using the same sender as APSS writes.
// An ARC resource returns this DRV's own active corner in the response word.
template<class Io>
const char *thorAdspArcRead(ThorActiveTcs &sender, Io &io, uint32_t address, uint32_t &corner)
{
    if (!address || (address & 3)) return "invalid-arc-address";
    uint32_t value = 0;
    const char *error = sender.transfer(io,address,0,&value);
    if (error) return error;
    if (value > 15) return "invalid-arc-response";
    corner = value;
    return nullptr;
}
'''
(p/'ThorAdspArcRead.h').write_text(h);(d/'ThorAdspArcRead.h').write_text(h)
