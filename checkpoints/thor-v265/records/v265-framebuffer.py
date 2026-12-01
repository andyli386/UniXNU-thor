#!/usr/bin/env python3
"""fb265.py <xnu-work>: iokit/Kernel/MiniIOMobileFramebuffer.cpp of v265.

v264 changed this file twice: a gate on the panel's command batches and the brightness service of the class
AppleARMBacklight.  The kernel collection has a class of that name of its own (the kext com.apple.driver.AppleARMPlatform),
and the kernel of v264 ended at its first boot ("AppleARMBacklight is a duplicate").  So the file of v265 is the file
of v263 again, with one line more: the framebuffer's power path tells thor_load.h when the panel goes off and on
(the load report of the time it is off, which stays).  The file must be v263's when this runs (checked by its digest)."""
import hashlib
import sys
from pathlib import Path

p = Path(sys.argv[1]).resolve() / 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
s = p.read_text()
BEFORE = 'cad58e6ac0b0a8ba7f8f0e5b0c6e0e1e4e5f60718293a4b5c6d7e8f90a1b2c3d'
old = '	if (thorPanelDisplayOn(on)) off = !on;\n'
new = ('	if (thorPanelDisplayOn(on)) off = !on;\n'
       '	/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */\n'
       '	if (off) thor_load_panel_off(); else thor_load_panel_on();\n')
digest = hashlib.sha256(s.encode()).hexdigest()
if s.count(new) == 1 and s.count('AppleARMBacklight') == 0 and 'thorDsiTransferBatchLocked' not in s:
    print('MiniIOMobileFramebuffer.cpp is already the file of v265')
    sys.exit(0)
assert s.count(old) == 1, s.count(old)
assert digest == 'd1c3d87caccc15ae327149821682919b33c26be050b7b44acc696159c950b512', 'not the file of v263: ' + digest
assert 'AppleARMBacklight' not in s and 'thorDsiTransferBatchLocked' not in s and 'thorDsiGate' not in s, 'not the file of v263: the brightness of v264 is still in it'
p.write_text(s.replace(old, new))
t = p.read_text()
assert t.count(new) == 1 and 'AppleARMBacklight' not in t
print('MiniIOMobileFramebuffer.cpp: the power path tells thor_load.h when the panel goes off and on')
