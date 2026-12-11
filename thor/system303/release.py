#!/usr/bin/env python3
"""Build the v303 RAM image and system pair offline. Never opens a phone."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import os_patch as op
import package as pkg
import thorimage as im

ROOT = HERE.parents[3]
SOURCE = ROOT / 'src/UniXNU-thor'
BASE_SHA = '17267c776f23e36e74529a77119fcdac6aa0c800fc081de73e2d5347c3d2399f'
SYSTEM_SHA = '0adcb6297ed5d0d64eceff40083e6473041b1f2ff2b687fb96d11cc636a2b0b5'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def package_boot(parent_dir, pub):
    meta = json.loads((parent_dir / 'unified-verification.json').read_text())
    assert meta['version'] == 302
    src = parent_dir / meta['image']
    old, fw, sig, parent = im.decode(src)
    assert parent == meta['image_sha256']
    assert im.sha(old[im.KERNEL_MEMBER]) == meta['kernel_sha256']
    assert len(meta['boot_args'].encode('ascii')) <= 1023
    payload=(pub/'dialer-install.bin').read_bytes();delta=json.loads((pub/'dialer-install.json').read_text())
    assert delta['sha256']==im.sha(payload)
    tree=im.parse_adt(old[pkg.ADT_MEMBER])
    for k in (pkg.PATCH_OFFSET,pkg.PATCH_BYTES):assert tree['/chosen'].pop(k)
    manifest=json.loads(old[im.MANIFEST_MEMBER]);manifest.pop('os_patch')
    for k in (pkg.PATCH_OFFSET,pkg.PATCH_BYTES):manifest['config_change']['chosen_selectors'].pop(k)
    title='Thor v303 - Built-in Dialer'
    menu,args=im.new_menu(old[im.MENU_MEMBER],dict(title=title,replace_args={}))
    assert args==meta['boot_args']
    adt=bytes(im.emit(tree,'/'))
    manifest.update(version=303,release_variant='v303-system',purpose=title,candidate_parent=parent,
     hardware_validated=False,flash_performed=False,fastboot_boot_performed=False,adt_sha256=im.sha(adt),
     candidate_change=['Install ThorDialer.app in the iPadOS Applications directory.'],kernel_change='Identical to the supplied v302 build.',
     diagnostic_delta='System contents only; no new kernel diagnostics.',
     candidate_parent_kernel_uuid=meta['kernel_uuid'],
     system_app={'id':'org.unixnu.thor.dialer','path':'/Applications/ThorDialer.app','install_delta_sha256':delta['sha256'],
     'delivery':'Recovery system delta; RAM boot never writes this delta from boot_a.'})
    manifest['config_change'].update(device_tree_changed=True,chosen_changed=True)
    members={pkg.PATCH_MEMBER:payload,im.KERNEL_MEMBER:old[im.KERNEL_MEMBER],pkg.ADT_MEMBER:adt,im.MENU_MEMBER:menu,im.MANIFEST_MEMBER:im.json_bytes(manifest)}
    with tempfile.TemporaryDirectory(dir=pub) as td:
     candidate=pkg.build(Path(td),members)
     all_files,fw_new,sig_new,new=im.decode(candidate)
     assert old.keys()==all_files.keys() and (fw,sig)==(fw_new,sig_new)
     differences=sorted(k for k in old if old[k]!=all_files[k])
     assert set(differences)==set(members)-{im.KERNEL_MEMBER}
     assert all(all_files[k]==val for k,val in members.items()) and im.parse_adt(all_files[pkg.ADT_MEMBER])==tree
     im.validate_menu(tomllib.loads(menu.decode()),manifest)
     _,offset,size,_=im.sections(candidate)
     with candidate.open('rb') as fd:
      fd.seek(offset);fat=Path(td)/'fs-check.fat';fat.write_bytes(fd.read(size))
     subprocess.run(['/sbin/fsck_msdos','-n',str(fat)],check=True)
     out=pub/'boot-thor-unixnu-v303-system.img'
     shutil.copy2(candidate,out);assert im.sha_file(out)==new
    receipt={'version':303,'variant':'system','image':out.name,'image_bytes':out.stat().st_size,'image_sha256':new,'parent_sha256':parent,
     'kernel_sha256':im.sha(all_files[im.KERNEL_MEMBER]),'kernel_uuid':meta['kernel_uuid'],'adt_sha256':im.sha(adt),
     'firmware_sha256':fw,'signature_sha256':sig,'changed_fat_members':differences,'system_app':manifest['system_app'],
     'os_patch_from_boot_partition':False,'filesystem_check':0,'hardware_validated':False}

    return receipt


def make_delta(folder, name, before, after, version):
    output = folder / (name + '.bin')
    op.make(SimpleNamespace(base=before, modified=after, output=output, version=version))
    description = output.with_suffix('.json')
    meta = json.loads(description.read_text())
    assert meta['records'] == 99 and meta['sha256'] == digest(output)
    meta['output'] = output.name
    description.write_text(json.dumps(meta, indent=2) + '\n')


def materialize(base, out, patch, expected):
    if out.exists():
        raise FileExistsError(out)
    subprocess.run(['cp', '-c', str(base), str(out)], check=True)
    target = op.ImageTarget(out)
    try:
        first = op.apply(patch, target)
        again = op.apply(patch, target)
        assert first['written'] == first['records'] == 99
        assert again['written'] == 0 and again['already'] == 99
    finally:
        if hasattr(target, 'close'):
            target.close()
    assert digest(out) == expected


def build(args):
    if not __debug__:
        raise SystemExit('Python assertions must be enabled')
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(args.output)
    if args.output.parent.resolve() != (ROOT / 'images').resolve():
        raise ValueError('choose an unused release directory under images/')
    baseline = args.baseline.resolve(strict=True)
    system = args.staged.resolve(strict=True)
    assert digest(baseline) == BASE_SHA and digest(system) == SYSTEM_SHA
    parent = args.parent.resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent, prefix='.v303-') as td:
        scratch = Path(td)
        pub = scratch / 'release'
        pub.mkdir()
        subprocess.run(['bash', str(SOURCE / 'userland/thor-dialer/build.sh'), str(pub)], check=True)
        make_delta(pub, 'dialer-install', baseline, system, 303)
        make_delta(pub, 'dialer-rollback', system, baseline, 302)
        full = pub / 'os-thor-v303-dialer.img'
        materialize(baseline, full, pub / 'dialer-install.bin', SYSTEM_SHA)
        materialize(full, scratch / 'restored.img', pub / 'dialer-rollback.bin', BASE_SHA)
        subprocess.run([sys.executable, '-I', str(HERE / 'verify-system.py'),
                        '--baseline', str(baseline), '--system', str(full),
                        '--ipa', str(pub / 'ThorDialer.ipa'), '--report', str(scratch / 'delta.json')],
                       cwd=ROOT, check=True)
        receipt = package_boot(parent, pub)
        for name in ('kernel-ipados18-thor.macho', 'mach.development.pong.unstripped'):
            src = parent / 'kernel' / name
            if name == 'kernel-ipados18-thor.macho':
                assert digest(src) == receipt['kernel_sha256']
            assert pkg.uuid_of(src) == receipt['kernel_uuid']
            (pub / 'kernel').mkdir(exist_ok=True)
            shutil.copy2(src, pub / 'kernel' / name)
        receipt.update(source_commit=subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                                                            text=True).strip(),
                       system_image=full.name, system_sha256=SYSTEM_SHA, base_sha256=BASE_SHA,
                       rollback_sha256=digest(pub / 'dialer-rollback.bin'),
                       device_writes=0, boot_argument_bytes=len(json.loads(
                           (parent / 'unified-verification.json').read_text())['boot_args'].encode('ascii')))
        (pub / 'unified-verification.json').write_text(json.dumps(receipt, indent=2) + '\n')
        files = sorted(p for p in pub.rglob('*') if p.is_file())
        (pub / 'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(pub)}\n' for p in files))
        if args.output.exists():
            raise FileExistsError(args.output)
        pub.rename(args.output)
        print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', required=True, type=Path, help='fresh v302 work tree with boot, receipt and symbols')
    parser.add_argument('--baseline', required=True, type=Path, help='local v302 OS window')
    parser.add_argument('--staged', required=True, type=Path, help='local v303 OS window with the approved signed app')
    parser.add_argument('--output', required=True, type=Path, help='new directory under images/')
    build(parser.parse_args())
