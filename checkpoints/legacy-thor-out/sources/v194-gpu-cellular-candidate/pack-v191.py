#!/opt/homebrew/bin/python3.13
from pathlib import Path
import hashlib,json,runpy,shutil,subprocess,tempfile,re,tomllib,os
out=Path(__file__).resolve().parent
helpers=runpy.run_path(str(out.parent/'v164-frame-modem'/'pack-v164.py'))
template=out/'boot-thor-unixnu-v189-cellular.img'
kernel=out/'kernel-v191/kernel-ipados18-thor.macho'
candidate=out/'boot-thor-unixnu-v191-metal-ttl-retry.img'
if candidate.exists(): raise SystemExit('candidate exists')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest_path=out/'v188-patches/runtime.json'; manifest=json.loads(manifest_path.read_text())
if manifest.get('intermediate_only'): raise SystemExit('intermediate runtime')
# Verify the exact staged payloads are embedded once in the prelinked kernel.
blob=kernel.read_bytes()
for name,rec in manifest['payloads'].items():
    p=out/'runtime'/name
    if p.stat().st_size!=rec['bytes'] or sha(p)!=rec['sha256']: raise SystemExit('payload mismatch '+name)
    count=blob.count(p.read_bytes())
    if count!=1: raise SystemExit(f'embedded payload count {name}: {count}')
# Validate and preserve the v189 FAT layout; only kernel and menu title are changed.
offset,prefix,signature=helpers['android_layout'](template)
orig=f'{template}@@{offset}'
old_title=b'[ui]\ntitle = "Thor v188 Candidate"'
helpers['validate_template'].__globals__['REF_TITLE']=old_title
config,members,_=helpers['validate_template'](orig)
new_config=config.replace(old_title,b'[ui]\ntitle = "Thor v191 Metal TTL"')
if new_config==config: raise SystemExit('title not replaced')
with tempfile.TemporaryDirectory(prefix='pack-v191.',dir=out) as td:
    td=Path(td); image=td/'boot.img'; menu=td/'unixnu.toml'; menu.write_bytes(new_config)
    shutil.copyfile(template,image); volume=f'{image}@@{offset}'
    subprocess.run(['mcopy','-o','-i',volume,kernel,helpers['KERNEL']],check=True)
    subprocess.run(['mcopy','-o','-i',volume,menu,helpers['TOML']],check=True)
    if helpers['android_layout'](image)!=(offset,prefix,signature): raise SystemExit('android layout changed')
    if helpers['fat_paths'](volume)!=members: raise SystemExit('FAT inventory changed')
    for member in sorted(members-{helpers['KERNEL'],helpers['TOML']}):
        if not member.endswith('/') and helpers['fat_digest'](volume,member)!=helpers['fat_digest'](orig,member): raise SystemExit('unexpected member '+member)
    if helpers['fat_digest'](volume,helpers['KERNEL'])!=sha(kernel): raise SystemExit('kernel readback mismatch')
    if helpers['fat_read'](volume,helpers['TOML'])!=new_config: raise SystemExit('menu readback mismatch')
    with image.open('r+b') as f: os.fsync(f.fileno())
    os.link(image,candidate)
print(json.dumps({'image':str(candidate),'bytes':candidate.stat().st_size,'sha256':sha(candidate),'kernel_sha256':sha(kernel),'payloads':manifest['payloads'],'fat_readback':True,'flash_performed':False,'fastboot_boot_performed':False},indent=2))
