#!/usr/bin/env python3
"""Host regression for the bounded optional surface-import hold."""
MAX_ENTRIES=64
MAX_BYTES=64*1024*1024
TTL_US=5_000_000

def prune(items, now, all_=False):
    gone=[]
    kept=[]
    for key, used, size in items:
        if all_ or now-used>TTL_US:
            gone.append(key)
        else:
            kept.append((key,used,size))
    while len(kept)>MAX_ENTRIES or sum(x[2] for x in kept)>MAX_BYTES:
        i=min(range(len(kept)), key=lambda j: kept[j][1])
        gone.append(kept.pop(i)[0])
    return kept,gone

items=[('surface',0,18_400_000)]
kept,gone=prune(items,1_500_000)
assert [x[0] for x in kept]==['surface'] and gone==[], (kept,gone)
kept,gone=prune(items,5_100_001)
assert kept==[] and gone==['surface'], (kept,gone)
kept,gone=prune(items,1_500_000,True)
assert kept==[] and gone==['surface'], (kept,gone)
items=[(str(i),i,1_048_576) for i in range(65)]
kept,gone=prune(items,65)
assert len(kept)==64 and gone==['0'], (len(kept),gone)
print('PASS: ordinary completion retains a recently reused import; TTL, pressure-style all trim, and 64-entry bound hold')
