#!/opt/homebrew/bin/python3.13
"""Repack software v206's signed PAS4 trial with the owned-shutdown-only retry policy."""
import argparse
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

out = Path(__file__).resolve().parent
root = out.parents[1]
tree = root / 'v207-shutdown-trial-build'
parent_dir = root / 'v206-cellular/trial-image'
parent_image = parent_dir / 'boot-thor-unixnu-v206-pas4-trial.img'
parent_sha = '622973a52ec96b823225e31587da5003129d809e069dd5615cef81dffbc9fb7a'
patch = out.parent / '0001-cape-owned-shutdown-retry.patch'
patch_sha = 'e5c9270589361d50fb8c8962f4a311a2a5c4dcc5b22d4d7f07b38bb71a915f77'
prior = runpy.run_path(str(parent_dir / 'package-probe.py'))
decode, sha, hash_file, pack = (prior[x] for x in ('decode', 'sha', 'fh', 'p'))
kernel_member, manifest_member, menu_member, adt_member = (prior[x] for x in ('k', 'm', 'c', 'a'))
image = out / 'boot-thor-unixnu-v207-pas4-shutdown-trial.img'
record = out / 'verification.json'
kernel = tree / 'kernel/kernel-ipados18-thor.macho'

def inputs():
    assert hash_file(patch) == patch_sha
    old, fw, sig, whole = decode(parent_image)
    assert whole == parent_sha
    assert (tree / 'final-build.status').read_text().strip() == '0'
    menu, args = pack['pack']['new_menu'](old[menu_member], {
        'title': 'Thor v207 - signed PAS4 shutdown retry trial', 'append_args': [], 'replace_args': {}})
    manifest = json.loads(old[manifest_member])
    assert prior['args'](old[menu_member]) == args == manifest['boot_args']
    assert prior['api']['parse_adt'](old[adt_member])['/chosen'][prior['prop']] == prior['on']
    manifest.update(version=207, release_variant='v207-pas4-shutdown-trial',
                    purpose='Signed PAS4 shutdown retry trial', candidate_parent=parent_sha,
                    candidate_change='Retry the completed Cape owned-shutdown refusal up to 50 times at 100 ms intervals.',
                    kernel_sha256=hash_file(kernel), kernel_source=str(kernel),
                    modem_trial={'selection':'/chosen/thor-pas4-probe=LE32(1)', 'permanent_service': False,
                                 'auth_retry': False, 'owned_shutdown_retry':'100ms x 50, known direct refusal only'},
                    source_patches={**manifest['source_patches'], patch.name:patch_sha})
    return old, fw, sig, {kernel_member: kernel.read_bytes(), menu_member: menu,
                           manifest_member: pack['json_bytes'](manifest)}

def verify(path):
    old, fw, sig, changes = inputs()
    got, current_fw, current_sig, image_hash = decode(path)
    assert (current_fw, current_sig) == (fw, sig) and got.keys() == old.keys()
    assert {k for k in old if old[k] != got[k]} == set(changes)
    assert all(got[k] == value for k, value in changes.items())
    menu = tomllib.loads(got[menu_member].decode())
    assert menu['boot'] == {'default':'xnu','timeout':2}
    args = prior['args'](got[menu_member])
    assert len(args.encode()) == 1020 and args == prior['args'](old[menu_member])
    pack['pack']['MENU']['verify_abi']()
    pack['pack']['MENU']['validate_menu'](menu, json.loads(got[manifest_member]))
    assert got[adt_member] == old[adt_member]
    k = got[kernel_member]
    markers = (b'THOR PAS4 STOP V207: attempt=', b'returned-refusal')
    assert all(x in k and x not in old[kernel_member] for x in markers)
    for marker in (b'THOR PAS4 PROBE: methods=', b'THOR PAS4 PROBE: stop=', b'probe-stop',
                   b'THOR PAS4 PROBE: aoss-off=', b'THOR PRESENT V206:', b'THOR BCM V206:'):
        assert marker in k
    runtime = json.loads((tree/'runtime/final-inputs.json').read_text())
    for name, spec in runtime['payloads'].items():
        payload = tree/'runtime'/name
        assert hash_file(payload) == spec['sha256'] and k.count(payload.read_bytes()) == 1
        subprocess.run(['codesign','--verify','--strict',str(payload)],check=True)
    old_info = json.loads((parent_dir/'verification.json').read_text())
    assert old_info['runtime'] == runtime
    drv = tree/'build-tree/build/pong-power'
    objects={}
    for name in ('PongPlatformResources.o','QcomSmem.o'):
        obj = subprocess.check_output(['xcrun','ar','p',str(drv/'libPongPower.a'),name])
        assert obj == (drv/name).read_bytes()
        objects[name] = sha(obj)
    assert objects['QcomSmem.o'] == old_info['archive_objects']['QcomSmem.o']
    assert objects['PongPlatformResources.o'] != old_info['archive_objects']['PongPlatformResources.o']
    assert markers[0] in (drv/'PongPlatformResources.o').read_bytes()
    _, offset, size, _ = pack['sections'](path)
    with tempfile.NamedTemporaryFile(dir=out,suffix='.fat') as tmp, path.open('rb') as file:
        file.seek(offset)
        tmp.write(file.read(size))
        tmp.flush()
        subprocess.run(['/sbin/fsck_msdos','-n',tmp.name],check=True,stdout=subprocess.DEVNULL)
    return dict(image=image.name, image_bytes=path.stat().st_size, image_sha256=image_hash,
                kernel_sha256=sha(k), kernel_uuid=subprocess.check_output(
                    ['xcrun','dwarfdump','--uuid',str(kernel)],text=True).split()[1],
                parent_sha256=parent_sha, source_patch_sha256=patch_sha,
                adt_sha256=sha(got[adt_member]), adt_chosen={prior['prop']:prior['on'].hex()},
                argument_bytes=len(args.encode()), archive_objects=objects,
                ui_runtime_sha256=runtime['payloads']['libpong-ui.dylib']['sha256'],
                filesystem_check=0, hardware_verification='pending', temporary_only=True,
                changed_members=sorted(changes), members={n:sha(blob) for n,blob in got.items()})

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=('package','verify'))
    action=parser.parse_args().action
    if image.exists() or action=='verify':
        info=verify(image)
        assert json.loads(record.read_text())==info
    else:
        assert hash_file(pack['FULL']) == pack['PARENT_FULL_SHA']
        old, _, _, changes = inputs()
        with tempfile.TemporaryDirectory(dir=out,prefix='.work-') as w:
            tmp=Path(w)
            full=tmp/'full.img'
            compact=tmp/'boot.img'
            shutil.copyfile(pack['FULL'],full)
            for i,(name,data) in enumerate({**changes,adt_member:old[adt_member]}.items()):
                local=tmp/str(i)
                local.write_bytes(data)
                subprocess.run(['mcopy','-o','-i',pack['volume'](full),str(local),'::'+name],check=True)
            pack['compact'](full,compact)
            info=verify(compact)
            (tmp/'info').write_bytes(pack['json_bytes'](info))
            os.replace(tmp/'info',record)
            os.link(compact,image)
    print(json.dumps(info,indent=2))

if __name__=='__main__':
    main()
