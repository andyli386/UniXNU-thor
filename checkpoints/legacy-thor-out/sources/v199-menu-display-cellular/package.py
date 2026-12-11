"""Package the menu control or integrated build and verify the assembled FAT bytes."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import tomllib

root = Path(__file__).resolve().parent.parent
h = runpy.run_path(str(root / 'v164-frame-modem/pack-v164.py'))
source = next((root / 'v197-worker-build-v195-runtime').glob('*.img'))
parent_sha = 'e25542e83d2dbd3f6d4c5e5a865543f001c145c8ae1e1beff0d0de907abc1677'
parent_kernel = '47bea231f8593b3c5ca5439dcf9d871d0f5709d020b2de20668b7ca751666114'
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--mode', choices=['control', 'integrated'], required=True)
p.add_argument('--drop', nargs='+', required=True)
args = p.parse_args()
integrated = args.mode == 'integrated'
out = root / ('v199-menu-display-cellular' if integrated else 'v199-menu-control')
name = 'v199-integrated' if integrated else 'v199-menu-control'
target = out / ('boot-thor-unixnu-' + name + '.img')
if target.exists() or (out / 'BUILD.json').exists():
    raise SystemExit('candidate already exists')
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
def data_sha(data):
    return hashlib.sha256(data).hexdigest()
def entry(data):
    config = tomllib.loads(data.decode())
    return next(e for e in config['entry'] if e.get('id') == config['boot']['default'])
def json_bytes(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()
def ensure(test, message):
    if not test:
        raise ValueError(message)

ensure(digest(source) == parent_sha, 'v197 image identity')
offset, prefix, tail = h['android_layout'](source)
old = f'{source}@@{offset}'
members = h['fat_paths'](old)
old_menu = h['fat_read'](old, h['TOML'])
old_args = entry(old_menu)['args']
manifest = json.loads(h['fat_read'](old, h['MANIFEST']))
ensure(old_args == manifest['boot_args'] and len(old_args.encode()) == 1040, 'v197 arguments')
tokens = old_args.split()
ensure(len(set(args.drop)) == len(args.drop), 'duplicate requested argument removal')
for token in args.drop:
    ensure(tokens.count(token) == 1, f'non-unique argument {token}')
    tokens.remove(token)
new_args = ' '.join(tokens)
ensure(new_args.isascii() and 0 < len(new_args.encode()) < 1024, 'EFI boot_args_v2 capacity')
new_menu = old_menu.replace(old_args.encode(), new_args.encode())
new_title = 'Thor v199 display and cellular' if integrated else 'Thor v199 menu control'
new_menu, count = re.subn(rb'(?m)^title = "Thor v197 GPU worker wait"$',
                         ('title = "' + new_title + '"').encode(), new_menu)
ensure(count == 1 and entry(new_menu)['args'] == new_args, 'new menu')
kernel_file = out / 'kernel/kernel-ipados18-thor.macho' if integrated else None
new_kernel_sha = digest(kernel_file) if kernel_file else parent_kernel
ensure(h['fat_digest'](old, h['KERNEL']) == parent_kernel, 'v197 FAT kernel')
runtime = root / ('v199-menu-display-cellular/runtime' if integrated else 'v196-gpu120-candidate/runtime')
bridge = runtime / 'PongMetalBridge.dylib' if integrated else root / 'v191-ttl-retry-candidate/runtime/PongMetalBridge.dylib'
payloads = [bridge, runtime/'libvulkan_freedreno.dylib', runtime/'libpong-ui.dylib',
            runtime/'libpong-settings-v185.dylib', root/'v151-balanced-rows/runtime/thor-apps-install']
source_name = 'v195 pre-submit Metal bridge' if integrated else 'v191 Metal bridge'
manifest.update(version=199, release_variant=name, boot_args=new_args, kernel_sha256=new_kernel_sha,
                kernel_source=str(kernel_file or source), runtime_source=source_name, candidate_parent='v197',
                config_change={'removed_default_args': args.drop}, purpose=new_title,
                candidate_change=('menu handoff, scanout claim, pre-submit surface recovery and modem signal discovery'
                                  if integrated else 'v197 kernel with size-bounded boot arguments'),
                hardware_validated=False, flash_performed=False, fastboot_boot_performed=False)
manifest_body = json_bytes(manifest)
with tempfile.TemporaryDirectory(dir=out, prefix='.pack-') as temp:
    tmp = Path(temp)
    image = tmp / 'boot.img'
    shutil.copyfile(source, image)
    vol = f'{image}@@{offset}'
    def replace(path, member):
        subprocess.run(['mcopy', '-o', '-i', vol, str(path), member], check=True)
    (tmp / 'unixnu.toml').write_bytes(new_menu)
    (tmp / 'manifest.json').write_bytes(manifest_body)
    replace(tmp/'unixnu.toml', h['TOML'])
    replace(tmp/'manifest.json', h['MANIFEST'])
    if kernel_file:
        replace(kernel_file, h['KERNEL'])
    ensure(h['android_layout'](image) == (offset, prefix, tail), 'Android header / firmware / signature changed')
    ensure(h['fat_paths'](vol) == members, 'FAT member inventory')
    changed = {h['TOML'], h['MANIFEST']}
    if integrated:
        changed.add(h['KERNEL'])
    stable = {m:h['fat_digest'](vol,m) for m in sorted(members - changed) if not m.endswith('/')}
    ensure(all(sha == h['fat_digest'](old,m) for m,sha in stable.items()), 'unexpected modified FAT files')
    ensure(h['fat_read'](vol,h['TOML']) == new_menu and h['fat_read'](vol,h['MANIFEST']) == manifest_body,'menu/manifest FAT readback')
    kernel = h['fat_read'](vol,h['KERNEL'])
    ensure(data_sha(kernel) == new_kernel_sha and struct.unpack_from('<II',kernel) == (0xfeedfacf,0x0100000c),'FAT ARM64 kernel')
    evidence = {}
    for path in payloads:
        data = path.read_bytes()
        ensure(kernel.count(data) == 1, f'{path.name} not uniquely embedded')
        subprocess.run(['/usr/bin/codesign','--verify','--strict',str(path)],check=True)
        evidence[path.name] = dict(bytes=len(data), sha256=data_sha(data), kernel_offset=kernel.index(data))
    meta = dict(version=199, variant=name, image=target.name, image_bytes=image.stat().st_size, image_sha256=digest(image),
                parent=source.name,parent_sha256=parent_sha, kernel_sha256=new_kernel_sha, payloads=evidence,
                original_args_bytes=len(old_args.encode()), args_bytes=len(new_args.encode()), removed=args.drop,
                fat_offset=offset, fat_readback=True, android_prefix_sha256=data_sha(prefix),
                unchanged_fat_files=stable, hardware_validated=False)
    if integrated:
        old_bridge = (root/'v191-ttl-retry-candidate/runtime/PongMetalBridge.dylib').read_bytes()
        ensure(kernel.find(old_bridge)<0,'old v191 bridge remains')
        for marker in (b'overdue GPU frame retired',b'THOR PAS4 SMP2P: phase=',b'inbound_word=',b'fatal=%d ready=%d handover=%d stop_ack=%d shutdown_ack=%d',b'_qcom_smem_mss_inbound',b'_pong_thor_mss_after_metadata'):
            ensure(marker in kernel, f'linked kernel marker missing: {marker!r}')
        older_build = root / 'v195-pre-submit-abort-build'
        ensure(digest(older_build/'PongMetalBridge.dylib') == evidence['PongMetalBridge.dylib']['sha256'],
               'linked bridge must match the signed v195 build output')
        source = older_build/'metal/NativeBridgeMetalFrontend.mm'
        source_code = source.read_text()
        ensure('const bool poison=failed && scheduled;' in source_code and
               'pongsurface::complete(displayHandoffs,poison,' in source_code,'v195 frontend source mismatch')
        meta['native_kernel_sha256'] = digest(out/'kernel/mach.development.pong')
        meta['metal_frontend'] = dict(source=str(source),source_sha256=digest(source),
                object_sha256=digest(older_build/'metal/PongMetalFrontend.o'))
        build = out/'build-tree/build'
        provenance = {}
        for name, driver, archive, expected_source in (
            ('PongAdrenoScanout','pong-adreno','libPongAdrenoPlatform.a',out/'device/drivers/PongAdreno/PongAdrenoScanout.cpp'),
            ('PongPlatformResources','pong-power','libPongPower.a',out/'device/drivers/PongPower/PongPlatformResources.cpp'),
            ('QcomSmem','pong-power','libPongPower.a',out/'device/drivers/PongPower/QcomSmem.c')):
            obj = build/driver/(name+'.o')
            included = subprocess.check_output(['/usr/bin/ar','-p',str(build/driver/archive),obj.name])
            ensure(included == obj.read_bytes(),f'{obj.name} missing or mismatched in linked archive')
            provenance[name] = dict(source_sha256=digest(expected_source),object_sha256=digest(obj),
                    archive=archive,archive_sha256=digest(build/driver/archive))
        meta['driver_inputs']=provenance
        meta['patches']={patch.name:digest(patch) for patch in sorted(out.glob('*.patch'))}
        meta['modem_firmware_ready']=None
        meta['modem_auth_performed']=None
    menu_check = root / 'v199-menu-release/verify-boot-menu.py'
    # Validate the packed bytes and both command-line ABIs before publication.
    # A missing/broken verifier must fail the build as well.
    subprocess.run(['/opt/homebrew/bin/python3.13','-I',str(menu_check),str(image)],check=True)
    meta['independent_menu_verifier_passed']=True
    if integrated:
        (tmp/'receipt.json').write_bytes(json_bytes(meta))
        evidence_check = subprocess.check_output(['/opt/homebrew/bin/python3.13','-I',str(out/'verify-v199.py'),
                  str(image),'--receipt',str(tmp/'receipt.json')],text=True)
        meta['runtime_lookup_check'] = json.loads(evidence_check)
        # The temp image is linked unchanged below. Present its stable published name.
        meta['runtime_lookup_check']['menu']['image'] = target.name
    with image.open('rb') as f:
        os.fsync(f.fileno())
    os.link(image, target)
    (out/'BUILD.json').write_bytes(json_bytes(meta))
    print(json_bytes(meta).decode())
