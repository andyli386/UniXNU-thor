import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parent
previous = out.parent / 'v171-freeze-diagnostics'
helpers = runpy.run_path(str(out.parent / 'v164-frame-modem' / 'pack-v164.py'))
template = previous / 'boot-thor-unixnu-v171-freeze-diagnostics.img'
native = out / 'kernel/kernel-ipados18-thor.macho'
candidate = out / 'boot-thor-unixnu-v172-swipe-stability.img'
if candidate.exists() or candidate.is_symlink():
    raise SystemExit('Candidate image already exists.')
offset, header_and_firmware, signature = helpers['android_layout'](template)
validate = helpers['validate_template']
old_title = b'[ui]\ntitle = "Thor v171 Freeze Diagnostics"'
validate.__globals__['REF_TITLE'] = old_title
original = f'{template}@@{offset}'
config, members, command_size = validate(original)
with native.open('rb') as stream:
    kernel_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
if helpers['fat_digest'](original, helpers['KERNEL']) == kernel_digest:
    raise SystemExit('The candidate kernel matches v171.')
config = config.replace(old_title, b'[ui]\ntitle = "Thor v172 Swipe Stability"')
with tempfile.TemporaryDirectory(prefix='pack-v172.', dir=out) as temporary:
    stage = Path(temporary)
    image = stage / 'boot.img'
    menu = stage / 'unixnu.toml'
    menu.write_bytes(config)
    shutil.copyfile(template, image)
    volume = f'{image}@@{offset}'
    for local, location in ((native, helpers['KERNEL']), (menu, helpers['TOML'])):
        subprocess.run(['mcopy', '-o', '-i', volume, local, location], check=True)
    if helpers['android_layout'](image) != (offset, header_and_firmware, signature):
        raise SystemExit('The Android header, firmware, or signature changed.')
    if helpers['fat_paths'](volume) != members:
        raise SystemExit('The FAT inventory changed.')
    for member in sorted(members - {helpers['KERNEL'], helpers['TOML']}):
        if not member.endswith('/') and helpers['fat_digest'](volume, member) != helpers['fat_digest'](original, member):
            raise SystemExit(f'Unexpected FAT payload change: {member}')
    if (helpers['fat_read'](volume, helpers['TOML']) != config
            or helpers['fat_digest'](volume, helpers['KERNEL']) != kernel_digest):
        raise SystemExit('The candidate boot menu or kernel failed FAT readback.')
    with image.open('r+b') as stream:
        os.fsync(stream.fileno())
    os.link(image, candidate)
print(f'Readback verified for Thor v172, {command_size} boot argument bytes: {candidate}', flush=True)
