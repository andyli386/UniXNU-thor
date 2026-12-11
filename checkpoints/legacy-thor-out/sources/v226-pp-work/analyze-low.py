from pathlib import Path
import json,re
p=Path(__file__).resolve().parent;out=p.parent
log=next((out/'recovery-v225-history-20261124T103253Z.9uTTym').glob('v225-*/timeline.tsv'))
lines=log.read_text(errors='replace').splitlines()
low=[]
for l in lines:
 m=re.search(r'Pong RAM: bank ([0-9]+) (0x[0-9a-f]+) \+ (0x[0-9a-f]+)',l)
 if m and int(m[2],16)<2**32:low.append({'bank':int(m[1]),'physical':m[2],'bytes':int(m[3],16)})
rows=[]
for l in lines:
 m=re.search(r'THOR SCANOUT BACKING V224: sid=(\d+) wrapped=(\d+) pitch=(\d+) panel_pitch=(\d+) state=([^ ]+)',l)
 if m:rows.append({'sid':int(m[1]),'pitch':int(m[3]),'bytes':int(m[3])*3200,'state':m[5]})
assert len(rows)==3 and len(low)==1
fb=out/'v225-unified/build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
d=Path('/__THOR_ARCHIVE__/THOR_ROOT-unixnu1029/uefi-thor/DarwinBootPkg/Driver')
owner=(d/'ThorOwnedLowRam.h').read_text();audit=(d/'ThorMemoryAudit.h').read_text();loader=(d/'DarwinBoot.c').read_text()
assert '#define THOR_LOW_HEADROOM    SIZE_64MB' in owner and 'SIZE_32MB + SIZE_4MB' in owner
base=lambda k:int(re.search(r'#define THOR_LOW_'+k+r'\s+(0x[0-9A-Fa-f]+)',audit)[1],16)
assert loader.index('FreePool (Tree); Tree = NULL;')<loader.index('LowRamLease = ThorTryLeaseLowRam')
assert 'kThorScratchLeaseBytes = 18ull << 20' in fb.read_text()
page=4096;headroom=64<<20;arena=base('END')-base('BASE');remaining=arena-headroom
three=sum(x['bytes']+page for x in rows)
j={'device_boot':str(log),'low_managed':low,'full_screen_backing':rows,'loader_staging_files_freed_before_low_reservation':True,'firmware_selected_shared_lease_bytes':36<<20,'existing_display_lease_bytes':18<<20,'current_scratch_tested_bytes':5760*3200,'dsi_lease_tail_bytes':page,'three_observed_slots_plus_headers_bytes':three,'low_arena_bytes':arena,'firmware_headroom_bytes':headroom,'max_theoretical_lease_bytes':remaining,'extra_beyond_max_to_keep_display_three_and_low_io_bytes':three+(18<<20)-remaining,'two_padded_plus_low_io_and_firmware_headroom':2*(5888*3200+page)+(18<<20)+headroom,'evidence':{ 'mdss': [l for l in lines if 'THOR DPU SCRATCH:' in l and ('latched' in l or 'dedicated firmware' in l)], 'smr_cb': [next(l for l in lines if 'smr3=' in l),next(l for l in lines if 'state=identity-observed' in l)]},'reference_urls':['https://unixnu.com/devices/pandora','https://unixnu.com/devices/zizhan']}
print(json.dumps(j,indent=2))
