#!/opt/homebrew/bin/python3.13
"""Build or inspect the v209 version-negotiation trial against the signed v208 read-only GLINK parent."""
import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import tomllib

out = Path(__file__).resolve().parent
root = out.parents[1]
parent = root/'v208-modem-trial-build'
prior_artifacts = root/'v208-cellular-glink/trial-image'
tree = root/'v209-modem-version-build'
base = prior_artifacts/'boot-thor-unixnu-v208-pas4-glink-trial.img'
base_sha = 'fff2e597149750b5f4d7198254127c395009504a59cf90d9934221f820775a2c'
kernel = tree/'kernel/kernel-ipados18-thor.macho'
image = out/'boot-thor-unixnu-v209-pas4-glink-version-trial.img'
record = out/'verification.json'
previous = runpy.run_path(str(root/'v206-cellular/trial-image/package-probe.py'))
p, sha, fh, decode = (previous[n] for n in ('p','sha','fh','decode'))
k,a,m,c = (previous[n] for n in ('k','a','m','c'))
api=previous['api']
prop='thor-glink-version'
pas_prop='thor-pas4-probe'
on=b'\1\0\0\0'
patch_name='0001-negotiate-owned-mss-version.patch'
patch_sha='bfe7e3078278fd81fabd950c2e8d67b40fcd9cef5c2f2c9a6acaefe7c7e955a9'
patches={**json.loads((prior_artifacts/'verification.json').read_bytes())['source_patches'],patch_name:patch_sha}
donor_names={'QcomSmem.c','QcomSmem.h','ThorMssVersion.h','ThorMssVersionKernel.inc','ThorPas4Kernel.inc'}
def inventory(path):
    return {str(x.relative_to(path)):fh(x) for x in path.rglob('*') if x.is_file()}

def parts():
    assert (tree/'release-build.status').read_text().strip()=='0'
    assert fh(tree/'prepare'/patch_name)==fh(root/'v209-cellular-version'/patch_name)==patch_sha
    assert all(fh(parent/'prepare'/name)==value for name,value in patches.items() if name!=patch_name)
    powermod=Path('device/drivers/PongPower')
    before=inventory(parent/powermod);after=inventory(tree/powermod)
    assert {x for x in set(before)|set(after) if before.get(x)!=after.get(x)} == donor_names
    for name in donor_names:
        source=root/'v209-cellular-version'/powermod/name
        assert fh(source)==after[name]
    xnu=Path('build-tree/.cache/xnu-work')
    for f in ('bsd/kern/kern_exec.c','bsd/kern/thor_console_v172_payload.h','iokit/Kernel/MiniIOMobileFramebuffer.cpp','osfmk/kern/task_policy.c'):
        assert fh(tree/xnu/f)==fh(parent/xnu/f)
    old,fw,sig,whole=decode(base)
    assert whole==base_sha and sha(old[k])==json.loads((prior_artifacts/'verification.json').read_bytes())['kernel_sha256']
    nodes=api['parse_adt'](old[a])
    assert bytes(api['emit'](nodes,'/'))==old[a] and prop not in nodes['/chosen'] and nodes['/chosen'][pas_prop]==on
    nodes['/chosen'][prop]=on
    dt=bytes(api['emit'](nodes,'/'))
    assert nodes==api['parse_adt'](dt)
    menu, args=p['pack']['new_menu'](old[c],{'title':'Thor v209 - signed PAS4 GLINK VERSION','append_args':[],'replace_args':{}})
    manifest=json.loads(old[m])
    assert args==manifest['boot_args']==previous['args'](old[c]) and manifest['version']==208
    manifest.update(version=209,purpose='Bounded signed PAS4 and GLINK VERSION exchange, software display control',
                    release_variant='v209-software-pas4-glink-version',candidate_parent=base_sha,
                    candidate_change='On signed READY, negotiate GLINK v1 with zero optional features, then run the existing STOP and shutdown.',
                    kernel_source=str(kernel),kernel_sha256=fh(kernel),adt_sha256=sha(dt),source_patches=patches,
                    config_change={'added':[],'adt':{'/chosen/'+prop:on.hex()}},
                    modem_trial={'auth_attempts':1,'permanent_service':False,'selection':{'/chosen/'+p:on.hex() for p in (prop,pas_prop)},
                    'glink':'version-only','glink_optional_features':0,'shutdown_retry':'known direct refusal only, 100 ms x 50'})
    return old,fw,sig,{k:kernel.read_bytes(),a:dt,m:p['json_bytes'](manifest),c:menu},after

def verify(path):
    old,fw,sig,changes,inputs=parts()
    got,fw2,sig2,whole=decode(path)
    assert (fw,sig,old.keys())==(fw2,sig2,got.keys())
    assert {x for x in old if old[x]!=got[x]}==set(changes)
    assert all(got[x]==v for x,v in changes.items())
    dt=api['parse_adt'](got[a]);assert dt['/chosen'][pas_prop]==on and dt['/chosen'].pop(prop)==on and bytes(api['emit'](dt,'/'))==old[a]
    cfg=tomllib.loads(got[c].decode());p['pack']['MENU']['verify_abi']()
    p['pack']['MENU']['validate_menu'](cfg,json.loads(got[m]))
    assert cfg['boot']=={'default':'xnu','timeout':2} and len(previous['args'](got[c]).encode())==1020
    report=json.loads((prior_artifacts/'verification.json').read_bytes())
    runtime=json.loads((tree/'runtime/final-inputs.json').read_bytes())
    assert report['runtime']==runtime
    for n,x in runtime['payloads'].items():
        payload=tree/'runtime'/n;blob=payload.read_bytes()
        assert x['sha256']==sha(blob) and old[k].count(blob)==got[k].count(blob)==1
        subprocess.run(['codesign','--verify','--strict',str(payload)],check=True)
    for token in (b'THOR SW V208: backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec',b'com.pong.thor.focus-v208.%s',
                  b'THOR PHOTO COPY V207:',b'THOR GPU V205: healthy kernel backend',b'THOR UI V205: software compositor selected',
                  b'THOR RPMH V204:',b'THOR BCM V206:',runtime['diagnostic_stage_path'].encode()+b'\0'):
        assert token in old[k] and token in got[k]
    for token in (b'THOR PAS4 PROBE: methods=',b'THOR PAS4 PROBE: stop=',b'THOR PAS4 STOP V207: attempt=',
                  b'THOR MSS GLINK OBS: worker=',b'THOR MSS GLINK OBS: phase=',b'ipcrtr_open_request=',b'part_off=%',b'desc_off=%',b'rx_off=%'):
        assert token in old[k] and token in got[k],token
    for token in (b"THOR GLINK V209: frame=",b"THOR GLINK V209: final=",b"thor-glink-version",b"blocked_cmd=%u tx_tail=%u rx_head=%u"):
        assert token not in old[k] and token in got[k],token
    symbols=subprocess.check_output(['xcrun','nm',str(tree/'kernel/mach.development.pong.unstripped')],text=True)
    assert '_qcom_smem_mss_glink_snapshot' in symbols and '_qcom_smem_mss_owned_stop' in symbols
    driver=tree/'build-tree/build/pong-power';old_driver=parent/'build-tree/build/pong-power'
    objects={}
    for n in ('PongPlatformResources.o','QcomSmem.o'):
        blob=subprocess.check_output(['xcrun','ar','p',str(driver/'libPongPower.a'),n])
        assert blob==(driver/n).read_bytes() and blob!=(old_driver/n).read_bytes()
        objects[n]=sha(blob)
    audit=json.loads(subprocess.check_output([os.sys.executable,'-I',str(out/'audit-driver-objects.py')],text=True))
    changed_objects={n for n,row in audit.items() if row['changed_sections']}
    assert changed_objects=={'pong-power/PongPlatformResources.o','pong-power/QcomSmem.o'}
    _,start,size,_=p['sections'](path)
    with tempfile.NamedTemporaryFile(dir=out,suffix='.fat') as f,path.open('rb') as source:
        source.seek(start);f.write(source.read(size));f.flush()
        subprocess.run(['/sbin/fsck_msdos','-n',f.name],check=True,stdout=subprocess.DEVNULL)
    return dict(image=image.name,image_sha256=whole,image_bytes=path.stat().st_size,parent_sha256=base_sha,
                kernel_sha256=sha(got[k]),kernel_uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',str(kernel)],text=True).split()[1],
                firmware_sha256=fw,signature_sha256=sig,adt_sha256=sha(got[a]),adt_delta={prop:on.hex()},adt_chosen={pas_prop:on.hex(),prop:on.hex()},
                boot_args=previous['args'](got[c]),source_patches=patches,
                driver_sources={n:inputs[n] for n in sorted(donor_names)},archive_objects=objects,object_audit_count=len(audit),object_audit_differences=sorted(changed_objects),
                runtime=runtime,changed_members=sorted(changes),filesystem_check=0,temporary_only=True,hardware_verification='pending',
                members={n:sha(blob) for n,blob in got.items()})

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('package','verify'))
    action=parser.parse_args().action
    if image.exists() or action=='verify':
        result=verify(image);assert json.loads(record.read_bytes())==result
    else:
        _,_,_,changes,_=parts()
        assert fh(p['FULL'])==p['PARENT_FULL_SHA']
        with tempfile.TemporaryDirectory(dir=out,prefix='.phase-') as w:
            d=Path(w);full=d/'full.img';tmp=d/'candidate.img'
            shutil.copyfile(p['FULL'],full)
            for i,(name,blob) in enumerate(changes.items()):
                source=d/str(i);source.write_bytes(blob)
                subprocess.run(['mcopy','-o','-i',p['volume'](full),str(source),'::'+name],check=True)
            p['compact'](full,tmp);result=verify(tmp)
            (d/'receipt').write_bytes(p['json_bytes'](result));os.replace(d/'receipt',record);os.link(tmp,image)
    print(p['json_bytes'](result).decode(),end='')

if __name__=='__main__':main()
