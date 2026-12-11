from pathlib import Path
import hashlib,json,runpy,tomllib
directory=Path(__file__).resolve().parent
root=directory.parent
v=root/'v209-cellular-version/trial-image'
ref=json.loads((v/'verification.json').read_bytes())
lib=runpy.run_path(str(v/'package.py'))
old,_,_,digest=lib['decode'](v/ref['image'])
assert digest==ref['image_sha256']
drop,add='pong_bo_prewarm=0','pong_cpu_policy=1'
cfg=lib['c'];meta=lib['m']
menu=old[cfg].decode()
assert menu.count(drop)==1 and 'pong_cpu_policy=' not in menu
menu=menu.replace(drop,add);data=tomllib.loads(menu);args=lib['previous']['args'](menu.encode())
before=lib['previous']['args'](old[cfg]);expected=before.split()
assert expected.count(drop)==1 and 'pong_ui_software=1' in expected and 'arp0=thor' in expected
expected[expected.index(drop)]=add
assert args.split()==expected and len(args.encode())==len(before.encode())==1020
manifest=json.loads(old[meta]);assert manifest['boot_args']==before
manifest['boot_args']=args
lib['p']['pack']['MENU']['verify_abi']()
lib['p']['pack']['MENU']['validate_menu'](data,manifest)
(directory/'candidate-menu.toml').write_text(menu)
record={'original_software_cellular_image':digest,'modeled_change':{drop:add},'bytes_of_boot_arguments':len(args.encode()),'menu_sha256':hashlib.sha256(menu.encode()).hexdigest(),'booted':False}
(directory/'menu-review.json').write_text(json.dumps(record,indent=2)+'\n')
print(record)
