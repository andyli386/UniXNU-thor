#!/opt/homebrew/bin/python3.13
from pathlib import Path
import runpy, shutil, tempfile, subprocess, hashlib, json, tomllib, re, os
base=Path('/__THOR_ARCHIVE__/THOR_LEGACY')
out=base/'thor-out/v192-gpu-ttl-candidate'
source=base/'thor-out/v191-ttl-retry-candidate/boot-thor-unixnu-v191-metal-ttl-retry.img'
helper=runpy.run_path(str(base/'thor-out/v164-frame-modem/pack-v164.py'),run_name='helper')
offset,header_sig,signature=helper['android_layout'](source)
orig=f'{source}@@{offset}'
config=helper['fat_read'](orig,helper['TOML'])
old=config.decode()
if 'fb_copy=0' not in old: raise SystemExit('expected fb_copy=0')
new=old.replace('title = "Thor v188 Candidate"','title = "Thor v192 GPU TTL"').replace('fb_copy=0','fb_copy=1')
if new==old: raise SystemExit('no change')
manifest=json.loads(helper['fat_read'](orig,helper['MANIFEST']))
manifest['boot_args']=next(e['args'] for e in tomllib.loads(new)['entry'] if e.get('type')=='xnu')
# copy to temp then replace only TOML and manifest
with tempfile.TemporaryDirectory(prefix='pack-v192.',dir=out) as td:
    image=Path(td)/'boot.img'; shutil.copyfile(source,image); vol=f'{image}@@{offset}'
    menu=Path(td)/'unixnu.toml'; menu.write_text(new)
    mf=Path(td)/'pong-boot-manifest.json'; mf.write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':'))+'\n')
    subprocess.run(['mcopy','-o','-i',vol,menu,helper['TOML']],check=True)
    subprocess.run(['mcopy','-o','-i',vol,mf,helper['MANIFEST']],check=True)
    if helper['fat_read'](vol,helper['TOML'])!=new.encode(): raise SystemExit('toml readback')
    if helper['fat_read'](vol,helper['MANIFEST'])!=mf.read_bytes(): raise SystemExit('manifest readback')
    os.sync()
    dest=out/'boot-thor-unixnu-v192-gpu-ttl.img'
    if dest.exists(): dest.unlink()
    os.link(image,dest)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report={'version':192,'source':str(source),'source_sha256':sha(source),'candidate':str(dest),'candidate_sha256':sha(dest),'kernel_unchanged':True,'runtime_ttl_from_v191':True,'boot_args':manifest['boot_args'],'config_change':'fb_copy=0 -> fb_copy=1; title updated; v191 5s TTL retained','fastboot_boot_performed':False,'flash_performed':False}
(out/'BUILD.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
