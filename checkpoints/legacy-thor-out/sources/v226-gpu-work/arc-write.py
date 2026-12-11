from pathlib import Path
import difflib
w=Path(__file__).resolve().parent;d=w/'arc-read';p=w.parent/'v226-pas1-work/device/drivers/PongPower'
f=d/'ThorActiveTcs.h';o=f.read_text();s=o
def change(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
change('''    // Only a read can leave an entry here. Do not reuse its slot or target
    // after an ambiguous response. ACTIVE0 stays available to GPU/board votes.''','''    // An ADSP command can leave an entry here. Do not reuse its slot or
    // resource after an ambiguous result. GPU/board votes retain ACTIVE0.''')
s=s.replace('pendingRead','pendingArc').replace('prior-read-address-quarantined','prior-arc-address-quarantined').replace('readDelays','arcDelays')
change('uint32_t value, uint32_t *response)\n    {','uint32_t value, uint32_t *response, bool adspWrite = false)\n    {\n        const bool scoped = response || adspWrite;')
change('(!response || id != 0)','(!scoped || id != 0)')
change('''        // A failed write can have changed a rail. Preserve the write sender's
        // original fail-closed policy. A read cannot change the rail: quarantine
        // only its slot and target. Never abort or reuse an unfinished command.
        if (response) pendingArc[selected] = address;''','''        // ADSP uses distinct cmd-db resources. A scoped failure retains its
        // slot and target, including any unconfirmed change to that rail.
        // Legacy writes keep their original sender-wide uncertain state.
        if (scoped) pendingArc[selected] = address;''')
change('if (response && arcDelays++ >= 200)','if (scoped && arcDelays++ >= 200)')
change('else if ((!response && progressed)', 'else if ((!scoped && progressed)')
change('''                if (response) {
                    pendingArc[selected] = 0;
                    *response = word;
                } else retained = false;''','''                if (scoped) pendingArc[selected] = 0;
                else retained = false;
                if (response) *response = word;''')
target='drivers/PongPower/ThorActiveTcs.h';(w/'arc-write-isolate.patch').write_text(''.join(difflib.unified_diff(o.splitlines(True),s.splitlines(True),'a/'+target,'b/'+target)))
f.write_text(s)
h=(p/'ThorAdspArcRead.h').read_text()+'''
// Caller has identified the board's dedicated lcx.lvl or lmx.lvl resource
// under powerLock. Its unconfirmed write must never stall unrelated votes.
template<class Io>
const char *thorAdspArcWrite(ThorActiveTcs &sender, Io &io, uint32_t address, uint32_t corner)
{
    if (!address || (address & 3)) return "invalid-arc-address";
    if (corner > 15) return "invalid-arc-corner";
    return sender.transfer(io,address,corner,nullptr,true);
}
'''
(p/'ThorAdspArcRead.h').write_text(h);(d/'ThorAdspArcRead.h').write_text(h)
