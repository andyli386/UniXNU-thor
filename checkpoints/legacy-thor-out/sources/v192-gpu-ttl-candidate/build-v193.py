#!/opt/homebrew/bin/python3.13
from pathlib import Path
import runpy, shutil, tempfile, subprocess, hashlib, json, tomllib, os
base=Path('/__THOR_ARCHIVE__/THOR_LEGACY')
out=base/'thor-out/v193-prewarm-off-candidate'
out.mkdir(parents=True, exist_ok=True)
source=base/'thor-out/v192-gpu-ttl-candidate/boot-thor-unixnu-v192-gpu-ttl.img'
helper=runpy.run_path(str(base/'thor-out/v164-frame-modem/pack-v164.py'),run_name='helper')
off,header_sig,signature=helper['android_layout'](source)
orig=f'{source}@@{off}'
config=helper['fat_read'](orig,helper['TOML'])
old=config.decode()
if 'fb_copy=1' not in old: raise SystemExit('expected fb_copy=1')
args=next(e['args'] for e in tomllib.loads(old)['entry'] if e.get('type')=='xnu')
if 'pong_bo_prewarm=' in args:
    args=args.replace('pong_bo_prewarm=1','pong_bo_prewarm=0')
else:
    args += ' pong_bo_prewarm=0'
if 'fb_threads=' in args:
    import re
    args=re.sub(r'fb_threads=\d+', 'fb_threads=4', args)
else:
    args += ' fb_threads=4'
# Replace only the xnu entry args, preserving all other FAT config bytes.
parsed=tomllib.loads(old)
old_args=next(e['args'] for e in parsed['entry'] if e.get('type')=='xnu')
import re
new=re.sub(r'title = \"Thor [^\"]+\"', 'title = \"Thor v193 Prewarm Off\"', old.replace(old_args,args), count=1)
if new==old: raise SystemExit('no config change')
manifest=json.loads(helper['fat_read'](orig,helper['MANIFEST']))
manifest['boot_args']=args
manifest['version']=193
manifest['purpose']='boot-only prewarm-off/thread4 candidate'
manifest['config_change']='pong_bo_prewarm=0; fb_threads=4; fb_copy=1; v191 5s TTL retained'
with tempfile.TemporaryDirectory(prefix='pack-v193.',dir=out) as td:
    image=Path(td)/'boot.img'; shutil.copyfile(source,image); vol=f'{image}@@{off}'
    menu=Path(td)/'unixnu.toml'; menu.write_text(new)
    mf=Path(td)/'pong-boot-manifest.json'; mf.write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':'))+'\n')
    subprocess.run(['mcopy','-o','-i',vol,menu,helper['TOML']],check=True)
    subprocess.run(['mcopy','-o','-i',vol,mf,helper['MANIFEST']],check=True)
    if helper['fat_read'](vol,helper['TOML'])!=new.encode(): raise SystemExit('toml readback')
    if helper['fat_read'](vol,helper['MANIFEST'])!=mf.read_bytes(): raise SystemExit('manifest readback')
    dest=out/'boot-thor-unixnu-v193-prewarm-off.img'
    if dest.exists(): dest.unlink()
    os.link(image,dest)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report={'version':193,'source':str(source),'source_sha256':sha(source),'candidate':str(dest),'candidate_sha256':sha(dest),'kernel_unchanged':True,'runtime_ttl_from_v191':True,'boot_args':args,'config_change':'pong_bo_prewarm=0; fb_threads=4; fb_copy=1; v191 5s TTL retained','fastboot_boot_performed':False,'flash_performed':False}
(out/'BUILD.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
(out/'boot-args-v193.txt').write_text(args+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
