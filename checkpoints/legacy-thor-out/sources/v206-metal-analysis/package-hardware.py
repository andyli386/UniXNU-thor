#!/opt/homebrew/bin/python3.13
"""Package and independently read back the v206 Metal control with v204 settings."""
import argparse, hashlib, json, os, runpy, shutil, subprocess, tempfile, tomllib
from pathlib import Path
root=Path(__file__).resolve().parent
base=root.parent/'v204-freeze-repair-final'
parent=base/'boot-thor-unixnu-v204-metal-cpu-present.img'
prior=json.loads((base/'BUILD-C.json').read_bytes())
release=root/'boot-thor-unixnu-v206-metal-cpu-present.img'
receipt=root/'BUILD-hardware.json'
kernel=root/'kernel/kernel-ipados18-thor.macho'
utils=runpy.run_path(str(root.parent/'v203-display-120hz/package-v203.py'))
pack=utils['pack'];fat=utils['fat'];decode=runpy.run_path(str(root/'prepare/fat_audit.py'))['decode']
dump=utils['json_bytes'];H=utils['sha'];file_sha=utils['sha_file']
members=['/efi/unixnu/payloads/kernel.macho','/efi/unixnu/unixnu.toml','/efi/unixnu/pong-boot-manifest.json']
basis_hash='314143a982e7ec294b360f783328a1ff70d5d3995db0890ebaef743e787226da'
newsha='06fa2108f2196e9aea9fb6be1d5c5cbb0635e85b9f7a21fd0a3df8998d27b75d'
bridge='PongMetalBridge.dylib';ABI=pack['PREV']['PREV']['MACHO']
def prepared():
 assert file_sha(parent)==basis_hash==prior['image_sha256']
 old,firm,sig,imgh=decode(parent)
 assert imgh==basis_hash
 kr,menu,meta=members
 actual=json.loads((root/'runtime/final-inputs.json').read_bytes())
 orig=json.loads((base/'runtime/final-inputs.json').read_bytes())
 assert set(orig['payloads'])==set(actual['payloads'])
 assert [n for n in actual['payloads'] if orig['payloads'][n]!=actual['payloads'][n]]==[bridge]
 assert actual['payloads'][bridge]['sha256']==newsha
 assert actual['pool_path']=='/private/var/thor-metal-pool-v206-'+newsha[:16]
 assert actual['diagnostic_stage_path']==orig['diagnostic_stage_path']
 assert file_sha(kernel)!=prior['kernel_sha256']==H(old[kr])
 title='Thor v206 hardware control - Metal compositor, CPU display copy'
 mt,args=pack['new_menu'](old[menu],dict(title=title,replace_args={}))
 om=json.loads(old[meta])
 assert om['version']==204 and args==om['boot_args']==prior['boot_args'] and len(args.encode())==1022
 m=dict(om,version=206,purpose=title,release_variant='hardware-control-metal-cpu-present',candidate_parent=basis_hash,candidate_change='Break cycles between completed handlers on independent queues; keep v204 display and GPU ownership policy.',kernel_sha256=file_sha(kernel),kernel_source=str(kernel),runtime_directory=actual['pool_path'],runtime_source='v204 signed runtime with v206 completion-wait bridge',bridge_sha256=newsha,bridge_uuid=actual['payloads'][bridge]['uuid'],hardware_validated=False,flash_performed=False,fastboot_boot_performed=False)
 return old,firm,sig,mt,dump(m),orig,actual
def verify(image):
 old,firm,sig,menu,meta,orig,rt=prepared()
 files,fw,sg,sha=decode(image)
 assert files.keys()==old.keys() and fw==firm and sg==sig
 assert {k for k in old if old[k]!=files[k]}==set(members)
 K=files[members[0]]
 assert K==kernel.read_bytes() and files[members[1]]==menu and files[members[2]]==meta
 manifest=json.loads(meta); config=tomllib.loads(menu.decode())
 assert config['boot']=={'timeout':2,'default':'xnu'}
 pack['MENU']['verify_abi']()
 av=pack['MENU']['validate_menu'](config,manifest)
 assert av[0]['argument_bytes']==1022
 assert all(manifest['boot_args'].split().count(a)==1 for a in ['pong_metal=1','pong_adreno_start=1','pong_gpu_scanout=1','fb_copy=0','fb_hz=120'])
 assert 'pong_ui_software=1' not in manifest['boot_args'].split()
 assert (base/'runtime'/bridge).read_bytes() not in K
 assert ('DYLD_LIBRARY_PATH='+orig['pool_path']).encode()+b'\0' not in K
 for marker in [rt['pool_path']+'/'+bridge,rt['pool_path']+'/libvulkan_freedreno.dylib','DYLD_LIBRARY_PATH='+rt['pool_path'],rt['diagnostic_stage_path']]:
  assert marker.encode()+b'\0' in K,marker
 assert b'native-metal: waitUntilCompleted refused a completed-handler cycle' in (root/'runtime'/bridge).read_bytes()
 assert b'THOR CONSOLE V204: %s diagnostic armed' in K and b'THOR RPMH V204:' in K
 all_payloads={**rt['payloads'],'thor-apps-install':prior['runtime']['thor-apps-install']}
 for n,record in all_payloads.items():
  src=(root.parent/'v151-balanced-rows/runtime' if n=='thor-apps-install' else root/'runtime')/n
  data=src.read_bytes()
  assert H(data)==record['sha256'] and len(data)==record['bytes'] and ABI(data)['uuid']==record['uuid'],n
  assert K.count(data)==1,n
  if n!=bridge:assert old[members[0]].count(data)==1,n
  subprocess.run(['codesign','--verify','--strict',src],check=True)
 _,offset,size,_=utils['sections'](image)
 with tempfile.NamedTemporaryFile(dir=root,suffix='.fat') as f:
  with image.open('rb') as got: got.seek(offset);f.write(got.read(size))
  f.flush();subprocess.run(['/sbin/fsck_msdos','-n',f.name],stdout=subprocess.DEVNULL,check=True)
 runtime={n:{**rec,'offset':K.index((root.parent/'v151-balanced-rows/runtime' if n=='thor-apps-install' else root/'runtime').joinpath(n).read_bytes())} for n,rec in all_payloads.items()}
 return dict(image=release.name,version=206,mode='hardware-control',image_sha256=sha,image_bytes=image.stat().st_size,kernel_sha256=H(K),firmware_sha256=fw,signature_sha256=sg,parent_sha256=basis_hash,boot_args=manifest['boot_args'],argument_bytes=1022,filesystem_check=0,pool_path=rt['pool_path'],diagnostic_path=rt['diagnostic_stage_path'],runtime=runtime,bridge_uuid=manifest['bridge_uuid'],source_patch_sha256=file_sha(root/'0001-break-cross-queue-completion-cycles.patch'),changed_fat_files=sorted(members),hardware_validated=False)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('action',choices=['package','verify']);args=parser.parse_args()
 if args.action=='package' and not release.exists():
  _,_,_,menu,meta,_,_=prepared()
  assert file_sha(utils['FULL'])==utils['PARENT_FULL_SHA']
  with tempfile.TemporaryDirectory(dir=root,prefix='.assembly-') as tmp:
   tmp=Path(tmp);full=tmp/'full.img';im=tmp/'new.img';shutil.copyfile(utils['FULL'],full)
   (tmp/'menu').write_bytes(menu);(tmp/'meta').write_bytes(meta)
   for src,kind in [(kernel,'KERNEL'),(tmp/'menu','TOML'),(tmp/'meta','MANIFEST')]:
    subprocess.run(['mcopy','-o','-i',utils['volume'](full),str(src),fat[kind]],check=True)
   utils['compact'](full,im)
   result=verify(im);(tmp/'build.json').write_bytes(dump(result));os.replace(tmp/'build.json',receipt);os.link(im,release)
 else:
  result=verify(release);assert result==json.loads(receipt.read_bytes())
 print(dump(result).decode(),end='')
