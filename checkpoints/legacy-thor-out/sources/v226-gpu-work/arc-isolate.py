from pathlib import Path
import difflib
w=Path(__file__).resolve().parent
d=w/'arc-read';f=d/'ThorActiveTcs.h';old=f.read_text();s=old
def change(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
change('    bool retained = false;', '''    bool retained = false;
    // Only a read can leave an entry here. Do not reuse its slot or target
    // after an ambiguous response. ACTIVE0 stays available to GPU/board votes.
    uint32_t pendingRead[3]{};''')
change('        pending = io.read(irqStatus);','''        if (address && (pendingRead[1] == address || pendingRead[2] == address))
            return "prior-read-address-quarantined";
        pending = io.read(irqStatus);''')
change('if (enabled >> commands || (!idle && !enabled))','if (enabled >> commands || (!idle && !enabled && !pendingRead[id]))')
change('if (selected < 0 && idle && !enabled', 'if (selected < 0 && !pendingRead[id] && (!response || id != 0) && idle && !enabled')
change('''        // After touching a slot, any ambiguous failure quarantines the sender
        // for this boot. Never abort, clear, or reissue an uncertain vote.
        retained = true;''','''        // A failed write can have changed a rail. Preserve the write sender's
        // original fail-closed policy. A read cannot change the rail: quarantine
        // only its slot and target. Never abort or reuse an unfinished command.
        if (response) pendingRead[selected] = address;
        else retained = true;
        unsigned readDelays = 0;
        auto pause = [&]() {
            if (response && readDelays++ >= 200) return false;
            io.delay();
            return true;
        };''')
change('                io.delay();\n            }','                if (!pause()) break;\n            }')
change('                retained = false;\n                if (response) *response = word;', '''                if (response) {
                    pendingRead[selected] = 0;
                    *response = word;
                } else retained = false;''')
change('            io.delay();\n        }\n        return "response-timeout-retained";','            if (!pause()) break;\n        }\n        return "response-timeout-retained";')
target='drivers/PongPower/ThorActiveTcs.h'
(w/'arc-isolate.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+target,'b/'+target)))
f.write_text(s)
