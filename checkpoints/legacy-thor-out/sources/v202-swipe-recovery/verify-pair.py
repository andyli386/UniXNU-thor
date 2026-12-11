#!/usr/bin/env python3
"""Independently compare the v202 A/B release files at their published paths."""
import json
from pathlib import Path
import runpy
import tomllib

root=Path(__file__).resolve().parent
pack=runpy.run_path(str(root/'package-v202.py'))
FAT=pack['FAT']
check=pack['check']
a,b=(pack['config'](name) for name in ('gpu','software'))
files=[root/cfg['image'] for cfg in (a,b)]
receipts=[pack['verify_existing'](name,cfg,p,root/cfg['receipt']) for name,cfg,p in zip(('gpu','software'),(a,b),files)]
check(FAT['android_layout'](files[0])==FAT['android_layout'](files[1]), 'A/B firmware or boot layout differs')
vols=[pack['volume'](p) for p in files]
inventories=[FAT['fat_paths'](v) for v in vols]
check(inventories[0]==inventories[1], 'A/B FAT inventory mismatch')
for member in inventories[0]-{FAT['TOML'],FAT['MANIFEST']}:
    if not member.endswith('/'):
        check(FAT['fat_digest'](vols[0],member)==FAT['fat_digest'](vols[1],member),'A/B member differs: '+member)
menus=[tomllib.loads(pack['read_member'](v,'TOML').decode()) for v in vols]
entries=[[e for e in m['entry'] if e.get('type')=='xnu'] for m in menus]
check(len(entries[0])==len(entries[1])==1, 'A/B XNU entry count')
words=[e[0]['args'].split() for e in entries]
remove=['pong_gpu_scanout=1','pong_metal=1','pong_adreno_start=1']
add=['pong_ui_software=1','fb_copy=0']
check(all(words[0].count(t)==1 for t in remove) and
      all(t not in words[0] for t in add) and
      [t for t in words[0] if t not in remove]+add==words[1], 'A/B argument delta')
check(menus[0]['ui']['title']==a['title'] and menus[1]['ui']['title']==b['title'], 'wrong A/B titles')
menus[1]['ui']['title']=menus[0]['ui']['title'];entries[1][0]['args']=entries[0][0]['args']
check(menus[0]==menus[1], 'different settings beyond the render control')
check(receipts[0]['runtime']==receipts[1]['runtime'] and receipts[0]['linked_functions']==receipts[1]['linked_functions'], 'A/B runtime or drivers differ')
print(json.dumps({'A':receipts[0]['image_sha256'],'B':receipts[1]['image_sha256'],'common_kernel_sha256':receipts[0]['kernel_sha256'],'A_argument_bytes':receipts[0]['final_menu'][0]['argument_bytes'],'B_argument_bytes':receipts[1]['final_menu'][0]['argument_bytes'],'B_removed':remove,'B_added':add,'only_changed_FAT_members':[FAT['TOML'],FAT['MANIFEST']]},indent=2))
