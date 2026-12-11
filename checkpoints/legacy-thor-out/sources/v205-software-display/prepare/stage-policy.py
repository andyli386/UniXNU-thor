from pathlib import Path
import difflib
import hashlib
import json

out=Path(__file__).resolve().parents[1]
parent=out.parent/'v204-freeze-repair-final'
driver=Path('device/drivers/PongAdreno')
xnu=Path('build-tree/.cache/xnu-work/bsd/kern')
hdr='''// SPDX-License-Identifier: MIT
#pragma once
#include <pexpert/pexpert.h>
#include <libkern/libkern.h>

/* Thor keeps the real CP and its acknowledged parent power votes in the
 * kernel when software composition is selected. Never publish a GPU endpoint
 * for an application or the render server in that mode. */
static inline int pongThorSoftwareDisplay(void)
{
    char board[16] = {0};
    unsigned software = 0;
    return PE_parse_boot_argn("arp0", board, sizeof(board)) &&
        strncmp(board, "thor", sizeof(board)) == 0 &&
        PE_parse_boot_argn("pong_ui_software", &software, sizeof(software)) && software == 1;
}
'''
pieces=[]
records={}
def edit(rel, changes=None, exact=None):
    dest=out/rel
    original=(parent/rel).read_text() if (parent/rel).is_file() else ''
    s=original
    if exact is not None:s=exact
    else:
        for old,new in changes:
            assert s.count(old)==1, (rel,old)
            s=s.replace(old,new)
    assert not dest.exists() or dest.read_text() in (original,s)
    dest.write_text(s)
    pieces.extend(difflib.unified_diff(original.splitlines(True),s.splitlines(True),('a/'+str(rel) if original else '/dev/null'),'b/'+str(rel)))
    records[str(rel)]={"parent_sha256":hashlib.sha256(original.encode()).hexdigest() if original else None,"sha256":hashlib.sha256(s.encode()).hexdigest()}

edit(driver/'ThorSoftwareDisplayPolicy.h', exact=hdr)
edit(xnu/'ThorSoftwareDisplayPolicy.h', exact=hdr)
edit(driver/'PongAdrenoNativeGlue.cpp',[
    ('#include "PongAdrenoScanout.h"', '#include "PongAdrenoScanout.h"\n#include "ThorSoftwareDisplayPolicy.h"'),
    ('    backend=device;\n    const IOReturn result=', '''    backend=device;
    if (pongThorSoftwareDisplay()) {
        IOLog("THOR GPU V205: healthy kernel backend; raw and Metal services withheld for software display\\n");
        return true;
    }
    const IOReturn result='''),
])
edit(driver/'PongAdrenoScanout.cpp',[
    ('#include "PongAdrenoScanout.h"', '#include "PongAdrenoScanout.h"\n#include "ThorSoftwareDisplayPolicy.h"'),
    ('    unsigned enabled=0;\n    if(scanout_gate', '''    if (pongThorSoftwareDisplay()) return;
    unsigned enabled=0;
    if(scanout_gate'''),
])
edit(xnu/'kern_exec.c',[
    ('#ifdef THOR_METAL_POOL_PAYLOAD_BYTES\nstatic unsigned thor_metal_pool_ready;', '#ifdef THOR_METAL_POOL_PAYLOAD_BYTES\n#include "ThorSoftwareDisplayPolicy.h"\nstatic unsigned thor_metal_pool_ready;'),
    ('thor_stage_metal_pool_trial(proc_t p)\n{\n\tvfs_context_t', '''thor_stage_metal_pool_trial(proc_t p)
{
	if (pongThorSoftwareDisplay()) {
		printf("THOR UI V205: software compositor selected; custom graphics library pool disabled\\n");
		return;
	}
	vfs_context_t'''),
])
(out/'0001-isolate-thor-software-compositor.patch').write_text(''.join(pieces))
(out/'policy-sources.json').write_text(json.dumps(records,indent=2)+'\n')
