#!/usr/bin/env python3
"""Pack and independently re-read the complete v202 Android boot image."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import tomllib

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent
V201=ROOT/'v201-desktop-freeze'
PREV=runpy.run_path(str(V201/'package-v201.py'))
FAT,MENU=PREV['FAT'],PREV['MENU']
check,sha,sha_file=PREV['check'],PREV['sha'],PREV['sha_file']
volume,read_member=PREV['volume'],PREV['read_member']
PARENT=PREV['IMAGE']
PARENT_SHA='533bd592d9ac27ee52e40a7452c24b71e3fc91d2d143fb7821c81371ab49f9b0'
CONSOLE='libpong-console-v202.dylib'
json_bytes=PREV['json_data']

def config(variant):
    data=json.loads((OUT/'release-variants.json').read_bytes())
    check(variant in data and re.fullmatch('[a-z0-9-]+',variant), 'unknown release variant')
    return data[variant]

def new_menu(raw,cfg):
    parent=tomllib.loads(raw.decode())
    section = re.compile(rb'(?ms)^(\[ui\]\s*\n)(.*?)(?=^\[|\Z)')
    def change(m):
        body,n=re.subn(rb'(?m)^title\s*=.*$',b'title = '+json.dumps(cfg['title']).encode(),m[2])
        check(n==1,'missing UI title')
        return m[1]+body
    menu,n=section.subn(change,raw)
    check(n==1,'unexpected UI sections')
    parent['ui']['title']=cfg['title']
    entry,=[e for e in parent['entry'] if e.get('type')=='xnu']
    old=entry['args'].split()
    for src,dest in cfg['replace_args'].items():
        check(old.count(src)==1 and dest not in old,'expected unique menu token '+src)
        old[old.index(src)]=dest
    for token in cfg.get('remove_args',[]):
        check(old.count(token)==1, 'missing or repeated argument '+token)
        old.remove(token)
    for new in cfg.get('append_args',[]):
        check(new not in old and new,'ambiguous extra argument')
        old.append(new)
    args=' '.join(old)
    check(menu.count(entry['args'].encode())==1,'non-unique menu command line')
    menu=menu.replace(entry['args'].encode(),args.encode())
    entry['args']=args
    check(tomllib.loads(menu.decode())==parent,'extra menu difference')
    return menu,args

def assets(kernel):
    receipts=json.loads((OUT/'runtime/final-inputs.json').read_bytes())
    prior=json.loads((V201/'BUILD.json').read_bytes())
    verify={}
    files=dict(receipts['payloads'])
    inst=PREV['INSTALLER']
    files[inst]=prior['runtime'][inst]
    for name,record in files.items():
        path=(ROOT/'v151-balanced-rows/runtime' if name==inst else OUT/'runtime')/name
        data=path.read_bytes()
        check(sha(data)==record['sha256'] and len(data)==record['bytes'],'artifact mismatch: '+name)
        check(kernel.count(data)==1,'expected one unique embedded artifact: '+name)
        subprocess.run(['/usr/bin/codesign','--verify','--strict',str(path)],check=True)
        info=PREV['PREV']['MACHO'](data)
        check(info.get('uuid')==record['uuid'],'embedded UUID mismatch '+name)
        if name!=CONSOLE:
            check(prior['runtime'][name]['sha256']==sha(data),'unexpected v201 core runtime difference: '+name)
        else:
            check(info.get('install_name')=='/pong/'+name,'diagnostic install name')
            check(receipts['diagnostic_stage_path'].encode()+b'\0' in kernel,'new diagnostic path missing')
            check((V201/'runtime/libpong-console-v201.dylib').read_bytes() not in kernel,'stale diagnostic embedded')
        verify[name]={'uuid':info['uuid'],'sha256':sha(data),'bytes':len(data),'offset':kernel.index(data)}
    for source_path in prior['configured_backboardd_lookup']:
        check(source_path.encode()+b'\0' in kernel,'v201 runtime pool path missing')
    for target in prior['features']['capture']['configured_targets']:
        check(target.encode()+b'\0' in kernel,'UI diagnostic target missing')
    for marker in ('THOR PAS4 SMP2P: phase=','auth-gated icc=baseline-unknown','overdue GPU frame retired','THOR CONSOLE V202: %s diagnostic armed'):
        check(marker.encode() in kernel,'missing compiled marker: '+marker)
    return verify

def make_manifest(previous,variant,cfg,args):
    kernel=OUT/'kernel/kernel-ipados18-thor.macho'
    rec=json.loads((OUT/'runtime/final-inputs.json').read_bytes())
    return dict(previous,version=202,release_variant=variant,candidate_parent=PARENT_SHA,purpose=cfg['title'],
                candidate_change=cfg['description'],config_change={'relative_to_v201':{'removed':cfg.get('remove_args',[]),'added':cfg.get('append_args',[]),'replaced':cfg.get('replace_args',{})}},boot_args=args,kernel_source=str(kernel),kernel_sha256=sha_file(kernel),
                diagnostic_stage_path=rec['diagnostic_stage_path'],diagnostic_sha256=rec['payloads'][CONSOLE]['sha256'],
                diagnostic_uuid=rec['payloads'][CONSOLE]['uuid'],hardware_validated=False,flash_performed=False,fastboot_boot_performed=False)

def verify(image,variant,cfg):
    check(sha_file(PARENT)==PARENT_SHA,'parent boot image does not match v201 release')
    a,b=volume(PARENT),volume(image)
    check(FAT['android_layout'](PARENT)==FAT['android_layout'](image),'UEFI/FDT or Android layout changed')
    members=FAT['fat_paths'](a)
    check(members==FAT['fat_paths'](b),'FAT inventory changed')
    stable={}
    for name in sorted(members-{FAT['KERNEL'],FAT['MANIFEST'],FAT['TOML']}):
        if not name.endswith('/'):
            stable[name]=FAT['fat_digest'](a,name)
            check(stable[name]==FAT['fat_digest'](b,name),'FAT entry changed: '+name)
    menu,args=new_menu(read_member(a,'TOML'),cfg)
    check(read_member(b,'TOML')==menu,'unexpected shipped menu')
    check(json.loads(read_member(b,'MANIFEST'))==make_manifest(json.loads(read_member(a,'MANIFEST')),variant,cfg,args),'incorrect manifest')
    menu_check=MENU['verify_image'](image)
    kernel=read_member(b,'KERNEL')
    check(kernel==(OUT/'kernel/kernel-ipados18-thor.macho').read_bytes(),'FAT kernel mismatch')
    payloads=assets(kernel)
    source=OUT/'build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
    framebuffer=json.loads((OUT/'framebuffer-inputs.json').read_bytes())
    check(framebuffer['merged_sha256']==sha_file(source) and framebuffer['merged_diff_sha256']==sha_file(OUT/'combined-framebuffer.patch'),'merged framebuffer input mismatch')
    for patch,digest in framebuffer['patches'].items():
        check(sha_file(OUT/patch)==digest,'framebuffer source patch mismatch '+patch)
    waiting=b'__ZN19IOMobileFramebuffer8waitSwapEjjy'
    check(b'THOR SWAP HISTORY: requested=' in kernel,'missing actual swap retirement implementation')
    check(sha_file(OUT/'runtime'/CONSOLE)=='721f59922f8f047c8941462bb724820e91d46b192dacd41a5c96b7f0787000c0' and
          (ROOT/'v202-capture-diagnostics'/CONSOLE).read_bytes()==(OUT/'runtime'/CONSOLE).read_bytes(),
          'wrong diagnostic build loaded')
    code=PREV['PREV']['functions'](kernel,[waiting,b'_pong_scanout_frame',b'_pong_scanout_call',b'_qcom_smem_mss_inbound',b'_pong_thor_mss_after_metadata'])
    old_wait=PREV['PREV']['functions'](read_member(a,'KERNEL'),[waiting])
    check(code[waiting.decode()]!=old_wait[waiting.decode()],'old waitSwap still linked')
    return dict(version=202,variant=variant,image=cfg['image'],image_sha256=sha_file(image),image_bytes=image.stat().st_size,
                kernel_sha256=sha(kernel),native_kernel_sha256=sha_file(OUT/'kernel/mach.development.pong'),parent=PARENT.name,parent_sha256=PARENT_SHA,
                final_menu=menu_check,boot_args_replaced=cfg['replace_args'],boot_args_removed=cfg.get('remove_args',[]),boot_args_appended=cfg.get('append_args',[]),
                runtime=payloads,linked_functions=code,framebuffer_inputs=framebuffer,v201_wait_swap=old_wait,unchanged_fat_members=stable,
                hardware_validated=False,flash_performed=False,fastboot_boot_performed=False)

def pack(variant,cfg,image,receipt):
    if image.exists():
        return verify_existing(variant,cfg,image,receipt)
    check(sha_file(PARENT)==PARENT_SHA,'wrong parent')
    with tempfile.TemporaryDirectory(prefix='.pack-',dir=OUT) as tmp:
        tmp=Path(tmp)
        target=tmp/'boot.img'
        shutil.copyfile(PARENT,target)
        src,dst=volume(PARENT),volume(target)
        menu,args=new_menu(read_member(src,'TOML'),cfg)
        (tmp/'unixnu.toml').write_bytes(menu)
        (tmp/'manifest.json').write_bytes(json_bytes(make_manifest(json.loads(read_member(src,'MANIFEST')),variant,cfg,args)))
        for path,member in ((OUT/'kernel/kernel-ipados18-thor.macho','KERNEL'),(tmp/'unixnu.toml','TOML'),(tmp/'manifest.json','MANIFEST')):
            subprocess.run(['mcopy','-o','-i',dst,str(path),FAT[member]],check=True)
        result=verify(target,variant,cfg)
        with target.open('rb') as fp:
            os.fsync(fp.fileno())
        (tmp/'receipt').write_bytes(json_bytes(result))
        os.replace(tmp/'receipt',receipt)
        os.link(target,image)
        return result

def verify_existing(variant,cfg,image,receipt):
    result=verify(image,variant,cfg)
    check(result==json.loads(receipt.read_bytes()),'published receipt mismatch')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('package','verify'));p.add_argument('variant')
    args=p.parse_args();cfg=config(args.variant)
    image=OUT/cfg['image'];receipt=OUT/cfg['receipt']
    if args.action=='package':
        with (OUT/'.pack.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            result=pack(args.variant,cfg,image,receipt)
    else:
        result=verify_existing(args.variant,cfg,image,receipt)
    print(json.dumps(result,indent=2))
