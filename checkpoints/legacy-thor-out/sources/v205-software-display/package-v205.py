"""Publish or verify the v205 software-display pair against v204 final and v203 B."""
import argparse,hashlib,json,os,runpy,shutil,subprocess,tempfile,tomllib
from pathlib import Path
out=Path(__file__).resolve().parent
parent=out.parent/'v204-freeze-repair-final'
v203=out.parent/'v203-display-120hz'
p=runpy.run_path(str(v203/'package-v203.py'))
base=parent/'boot-thor-unixnu-v204-metal-cpu-present.img'
bmenu=v203/'boot-thor-unixnu-v203-b-software-120hz.img'
volatile=out/'runtime/final-inputs.json'
base_sha='314143a982e7ec294b360f783328a1ff70d5d3995db0890ebaef743e787226da'
kernel=out/'kernel/kernel-ipados18-thor.macho'
fat=p['fat']; H=p['sha']; fh=p['sha_file']; V=p['volume']; read=p['read']; sec=p['sections']; JB=p['json_bytes']
check=p['check']
names={'private':'boot-thor-unixnu-v205-software-private-gpu.img','control':'boot-thor-unixnu-v205-software-gpu-off.img'}
titles={'private':'Thor v205 - software compositor, private GPU power','control':'Thor v205 - software compositor, GPU off'}
def inputs(mode):
    parent_config=json.loads(read(V(base),'MANIFEST'))
    receipt=json.loads(volatile.read_bytes())
    di=Path(receipt['diagnostic_stage_path']).name
    chosen=p['pack']['new_menu'](read(V(bmenu),'TOML'),dict(title=titles[mode],replace_args={},append_args=['pong_adreno_start=1'] if mode=='private' else []))
    menu,args=chosen
    words=args.split()
    check(len(set(words))==len(words),'duplicate bootarg')
    check({'pong_ui_software=1','fb_hz=120','fb_copy=0','arp0=thor','keepsyms=1'}<=set(words),'software params')
    check(all(not any(a.startswith(k+'=') for a in words) for k in ('pong_metal','pong_gpu_scanout','pong_metal_global','fbscale','fbwidth','fbheight')),'competing renderer or geometry')
    check(('pong_adreno_start=1' in words)==(mode=='private'),'GPU control')
    check(len(args.encode())<=1023,'UEFI ABI')
    settings=tomllib.loads(menu.decode())
    check(settings['boot']=={'timeout':2,'default':'xnu'},'timeout')
    m=dict(parent_config,version=205,purpose=titles[mode],release_variant='software-'+mode,candidate_parent=base_sha,boot_args=args,
      candidate_change='Use the stock native-size CPU compositor and presenter. Withhold custom graphics services and the bridge pool. Capture app transitions.',
      config_change=dict(menu_reference='v203 B',added=['pong_adreno_start=1'] if mode=='private' else []),
      kernel_source=str(kernel),kernel_sha256=fh(kernel),diagnostic_stage_path=receipt['diagnostic_stage_path'],
      diagnostic_sha256=receipt['payloads'][di]['sha256'],diagnostic_uuid=receipt['payloads'][di]['uuid'],
      graphics_runtime_active=False,gpu_private_boot=mode=='private',
      runtime_source='Retained v204 components; custom graphics pool disabled in software mode',
      diagnostic_delta='v205 per-boot diagnostics; ordinary and unstripped symbols retained for offline analysis')
    return menu,JB(m)
def verify(image,mode):
    check(fh(base)==base_sha and fh(bmenu)=='73ee7d7fb1250205365e850ca74eb5b15cb1f1fe5c0e3de79b7b5dd79880d424','parent identity')
    front,off,size,sig=sec(image); original,oo,ss,osig=sec(base);front[12:16]=original[12:16]
    check(front==original and sig==osig and oo==off and size<=ss+1048576,'Android layout/size')
    dest=V(image);src=V(base)
    members=fat['fat_paths'](dest);check(members==fat['fat_paths'](src),'FAT inventory')
    diff=[];digests={}
    for key in sorted(members):
      if key.endswith('/'):continue
      digests[key]=fat['fat_digest'](dest,key)
      if digests[key]!=fat['fat_digest'](src,key):diff.append(key)
    check(set(diff)=={fat[k] for k in ('KERNEL','TOML','MANIFEST')},'FAT delta')
    menu,manifest=inputs(mode)
    check(read(dest,'TOML')==menu and read(dest,'MANIFEST')==manifest,'menu/manifest bytes')
    p['pack']['MENU']['verify_abi']()
    arg_receipt=p['pack']['MENU']['validate_menu'](tomllib.loads(menu.decode()),json.loads(manifest))
    K=read(dest,'KERNEL');check(K==kernel.read_bytes() and H(K)!=json.loads((parent/'BUILD-C.json').read_bytes())['kernel_sha256'],'kernel')
    receipt=json.loads(volatile.read_bytes()); abi=p['pack']['PREV']['PREV']['MACHO']
    for name,expect in receipt['payloads'].items():
      path=out/'runtime'/name;data=path.read_bytes(); check(K.count(data)==1 and H(data)==expect['sha256'] and len(data)==expect['bytes'] and abi(data)['uuid']==expect['uuid'],'runtime '+name)
      subprocess.run(['codesign','--verify','--strict',str(path)],check=True)
    di=Path(receipt['diagnostic_stage_path']).name
    check(di=='libpong-console-v205.dylib' and receipt['diagnostic_stage_path'].encode()+bytes(1) in K,'v205 console path')
    check((parent/'runtime/libpong-console-v204.dylib').read_bytes() not in K,'old diagnostic')
    for marker in ('THOR GPU V205: healthy kernel backend','THOR UI V205: software compositor selected','THOR RPMH V204:','THOR APP ROLE V205: at_us=','auth-gated icc=baseline-unknown'):
      check(marker.encode() in K,marker)
    sym=p['pack']['PREV']['PREV']['functions']
    targets=[b'__Z23PongAdrenoPublishClientP13PongCpBackend',b'_pong_scanout_initialize']
    linked=sym(K,targets);prior=sym(read(src,'KERNEL'),targets)
    check(all(prior[k]!=linked[k] for k in linked),'linked driver')
    with tempfile.NamedTemporaryFile(dir=out,suffix='.fat') as f:
      with image.open('rb') as srcf:srcf.seek(off);f.write(srcf.read(size))
      f.flush();subprocess.run(['/sbin/fsck_msdos','-n',f.name],check=True,stdout=subprocess.DEVNULL)
    return dict(image=names[mode],image_sha256=fh(image),image_bytes=image.stat().st_size,kernel_sha256=H(K),parent_sha256=base_sha,argument_check=arg_receipt,
                boot_args=json.loads(manifest)['boot_args'],runtime=receipt,members=digests,linked_functions=linked,parent_functions=prior,
                filesystem_check=0,mode=mode,validated_on_device=False)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=('package','verify'));ap.add_argument('mode',choices=names);a=ap.parse_args()
    image=out/names[a.mode];record=out/('BUILD-'+a.mode+'.json')
    if a.action=='verify' or image.is_file():
      info=verify(image,a.mode);check(info==json.loads(record.read_bytes()),'published record')
    else:
      check(fh(p['FULL'])==p['PARENT_FULL_SHA'],'full FAT geometry')
      with tempfile.TemporaryDirectory(dir=out,prefix='.pack-') as tmp:
        d=Path(tmp);full=d/'full.img';candidate=d/'compact.img';shutil.copyfile(p['FULL'],full)
        menu,manifest=inputs(a.mode);(d/'menu').write_bytes(menu);(d/'manifest').write_bytes(manifest)
        for f,n in ((kernel,'KERNEL'),(d/'menu','TOML'),(d/'manifest','MANIFEST')):
          subprocess.run(['mcopy','-o','-i',V(full),str(f),fat[n]],check=True)
        p['compact'](full,candidate);info=verify(candidate,a.mode)
        (d/'record').write_bytes(JB(info));os.replace(d/'record',record);os.link(candidate,image)
    print(JB(info).decode(),end='')
if __name__=='__main__':main()
