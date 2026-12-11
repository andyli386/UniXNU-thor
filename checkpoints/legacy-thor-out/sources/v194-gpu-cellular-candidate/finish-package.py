import hashlib
import json
from pathlib import Path
import runpy

out = Path(__file__).resolve().parent
template = out.parent/'v186-cellular/boot-thor-unixnu-v186-cellular.img'
image = out/'boot-thor-unixnu-v187-cellular.img'

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def record(path):
    return json.loads(path.read_text())

def manifests():
    for v in range(170,188):
        p = out/f'v{v}-patches'
        if p.is_dir():
            yield p

staging = out/'v187-patches'
if not (out/'pack.ready').is_file() or not (out/'kernel/verified.ready').is_file():
    raise SystemExit('Cannot release before kernel and FAT verification')
helpers = runpy.run_path(str(out.parent/'v164-frame-modem/pack-v164.py'))
offset, _, _ = helpers['android_layout'](image)
volume = f'{image}@@{offset}'
previous_volume = f'{template}@@{offset}'
members = helpers['fat_paths'](volume)
if members != helpers['fat_paths'](previous_volume):
    raise SystemExit('Image member inventory mismatch')
kernel_hash = digest(out/'kernel/kernel-ipados18-thor.macho')
if helpers['fat_digest'](volume,helpers['KERNEL']) != kernel_hash:
    raise SystemExit('Kernel in final image differed from the verified Mach-O')
if not record(out/'PONG_BUILD_RESULT.json')['build_complete']:
    raise SystemExit('Incomplete XNU build')
sources = {}
for p in manifests():
    f=p/'source-commits.json'
    if f.is_file():
        sources.update(record(f))
result = {
    'version':187, 'reference_version':186, 'profile':'Pong-iPadOS18-22H374-Darwin24',
    'image':image.name, 'image_bytes':image.stat().st_size, 'image_sha256':digest(image),
    'reference_image_sha256':digest(template),
    'kernel_macho_sha256':kernel_hash, 'kernel_sha256':digest(out/'kernel/mach.development.pong'),
    'fat_readback':True,'fat_members':len(members),
    'source_inputs':record(staging/'source-commits.json'), 'recorded_component_revisions':sources,
    'component_files':record(staging/'device.json'),
    'firmware_test':'not booted by this build',
}
if (staging/'xnu.json').is_file():
    result['xnu_overlay']=record(staging/'xnu.json')
if (staging/'boot-args.txt').is_file():
    result['boot_args_sha256']=digest(staging/'boot-args.txt')
result['baseline_source_inputs']=record(out.parent/'v186-cellular/release-v186.json')['source_inputs']
runpy.run_path(str(out/'audit-release-code.py'),run_name='__main__')
result['compiled_checks']=record(out/'reviewed-code.json')
receipt=out/'release-v187.json'
receipt.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(receipt)
print(image.name, result['image_bytes'], result['image_sha256'])
