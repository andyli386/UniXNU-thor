#!/usr/bin/env python3
import json
import runpy
from pathlib import Path
import tomllib
p=runpy.run_path(str(Path(__file__).with_name('package-v203.py')))
root=p['OUT']
variants=json.loads(p['VARIANTS'].read_bytes())
receipts=[json.loads((root/('BUILD-'+v+'.json')).read_bytes()) for v in ('B','C')]
images=[root/variants[v]['image'] for v in ('B','C')]
r,s=receipts
assert r['image_sha256']!=s['image_sha256'] and all(p['sha_file'](i)==v['image_sha256'] for i,v in zip(images,receipts))
assert r['kernel_sha256']==s['kernel_sha256'] and r['runtime']==s['runtime'] and r['linked_functions']==s['linked_functions']
changed={p['fat']['TOML'],p['fat']['MANIFEST']}
assert r['members'].keys()==s['members'].keys()
assert {k for k in r['members'] if r['members'][k]!=s['members'][k]}==changed
menus=[tomllib.loads(p['read'](p['volume'](image),'TOML').decode()) for image in images]
entries=[next(i for i in m['entry'] if i.get('type')=='xnu') for m in menus]
b,c=[e['args'].split() for e in entries]
assert [t for t in b if t not in variants['C']['remove_args']]+variants['C']['add_args']==c
assert len(b)==len(set(b)) and len(c)==len(set(c))
print(json.dumps(dict(B=r['image_sha256'],C=s['image_sha256'],bytes=[v['image_bytes'] for v in receipts],
                        common_kernel=r['kernel_sha256'],changed_FAT_members=sorted(changed),
                        argument_bytes=[v['final_menu'][0]['argument_bytes'] for v in receipts],
                        removed_from_B=variants['C']['remove_args'],added_to_C=variants['C']['add_args']),indent=2))
