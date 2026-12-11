#!/opt/homebrew/bin/python3.13
"""Assemble and compare the v208 software-display and signed-PAS4 GLINK trial images."""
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
parent = root/'v208-software-display'
tree = root/'v208-modem-trial-build'
base = parent/'boot-thor-unixnu-v208-software-display.img'
base_sha = '259352cdbd517443b281357a5c041f2a76d872e4a43e9fd01825c90cb0403e01'
kernel = tree/'kernel/kernel-ipados18-thor.macho'
image = out/'boot-thor-unixnu-v208-pas4-glink-trial.img'
record = out/'verification.json'
previous = runpy.run_path(str(root/'v206-cellular/trial-image/package-probe.py'))
p, sha, fh, decode = (previous[n] for n in ('p','sha','fh','decode'))
k,a,m,c = (previous[n] for n in ('k','a','m','c'))
api=previous['api']
prop='thor-pas4-probe'
on=b'\1\0\0\0'
patches={
 '0002-cape-optional-provider-owned-pas-probe.patch':'eaaf274b4de8ce307a975648265e24b842a0e584ba9490232396734233504c9d',
 '0003-gate-graceful-stop-on-observed-ready.patch':'07154579a82f9f2023813e735f811206fdaee649efa76bfda5fe13dbf1558d00',
 '0001-cape-owned-shutdown-retry.patch':'e5c9270589361d50fb8c8962f4a311a2a5c4dcc5b22d4d7f07b38bb71a915f77',
 '0001-observe-mss-glink.patch':'e27ea7d694c1e7ad4743a856e3f4201a6f2531318ce61d82ccddee161b885e12',
}
donor_names={'PongPlatformResources.cpp','QcomSmem.c','QcomSmem.h','ThorMssGlinkObserve.inc',
             'ThorPas4Kernel.inc','ThorPasProbe.h'}
def inventory(path):
    return {str(x.relative_to(path)):fh(x) for x in path.rglob('*') if x.is_file()}

def parts():
    assert (tree/'release-build.status').read_text().strip()=='0'
    assert all(fh(tree/'prepare'/name)==value for name,value in patches.items())
    powermod=Path('device/drivers/PongPower')
    before=inventory(parent/powermod);after=inventory(tree/powermod)
    assert {x for x in set(before)|set(after) if before.get(x)!=after.get(x)} == donor_names
    for name in donor_names:
        source=root/'v208-cellular-glink'/powermod/name
        if not source.exists():
            source=root/'v207-shutdown-trial-build'/powermod/name
        assert fh(source)==after[name]
    xnu=Path('build-tree/.cache/xnu-work')
    for f in ('bsd/kern/kern_exec.c','bsd/kern/thor_console_v172_payload.h','iokit/Kernel/MiniIOMobileFramebuffer.cpp','osfmk/kern/task_policy.c'):
        assert fh(tree/xnu/f)==fh(parent/xnu/f)
    old,fw,sig,whole=decode(base)
    assert whole==base_sha and sha(old[k])==json.loads((parent/'verification.json').read_bytes())['kernel_sha256']
    nodes=api['parse_adt'](old[a])
    assert bytes(api['emit'](nodes,'/'))==old[a] and prop not in nodes['/chosen']
    nodes['/chosen'][prop]=on
    dt=bytes(api['emit'](nodes,'/'))
    assert nodes==api['parse_adt'](dt)
    menu, args=p['pack']['new_menu'](old[c],{'title':'Thor v208 - signed PAS4 GLINK observer','append_args':[],'replace_args':{}})
    manifest=json.loads(old[m])
    assert args==manifest['boot_args']==previous['args'](old[c]) and manifest['version']==208
    manifest.update(purpose='Signed PAS4 and read-only MSS GLINK observation on the v208 software-display build',
                    release_variant='v208-software-pas4-glink',candidate_parent=base_sha,
                    candidate_change='One signed PAS4 boot, read-only SMEM GLINK samples, bounded stock STOP and owned secure shutdown.',
                    kernel_source=str(kernel),kernel_sha256=fh(kernel),adt_sha256=sha(dt),
                    config_change={'added':[],'adt':{'/chosen/thor-pas4-probe':on.hex()}},
                    source_patches=patches,modem_trial={'auth_attempts':1,'shutdown_retry':'known direct refusal only, 100 ms x 50',
                        'permanent_service':False,'selection':'/chosen/thor-pas4-probe=LE32(1)','glink':'read-only'})
    return old,fw,sig,{k:kernel.read_bytes(),a:dt,m:p['json_bytes'](manifest),c:menu},after

def verify(path):
    old,fw,sig,changes,inputs=parts()
    got,fw2,sig2,whole=decode(path)
    assert (fw,sig,old.keys())==(fw2,sig2,got.keys())
    assert {x for x in old if old[x]!=got[x]}==set(changes)
    assert all(got[x]==v for x,v in changes.items())
    dt=api['parse_adt'](got[a]);assert dt['/chosen'].pop(prop)==on and bytes(api['emit'](dt,'/'))==old[a]
    cfg=tomllib.loads(got[c].decode());p['pack']['MENU']['verify_abi']()
    p['pack']['MENU']['validate_menu'](cfg,json.loads(got[m]))
    assert cfg['boot']=={'default':'xnu','timeout':2} and len(previous['args'](got[c]).encode())==1020
    report=json.loads((parent/'verification.json').read_bytes())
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
                firmware_sha256=fw,signature_sha256=sig,adt_sha256=sha(got[a]),adt_delta={prop:on.hex()},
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
