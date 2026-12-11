import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parent
previous = out.parent / 'v165-graphics-cellular'
helpers = runpy.run_path(str(out.parent / 'v164-frame-modem' / 'pack-v164.py'))
template = previous / 'boot-thor-unixnu-v165-graphics-cellular.img'
native = out / 'kernel/kernel-ipados18-thor.macho'
candidate = out / 'boot-thor-unixnu-v166-frame-sync.img'
if candidate.exists() or candidate.is_symlink():
    raise SystemExit('Candidate image already exists.')
offset, _, _ = helpers['android_layout'](template)
validate = helpers['validate_template']
old_title = b'[ui]\ntitle = "Thor v165 Graphics and Cellular"'
validate.__globals__['REF_TITLE'] = old_title
config, _, command_size = validate(f'{template}@@{offset}')
config = config.replace(old_title, b'[ui]\ntitle = "Thor v166 Frame Sync"')
with tempfile.TemporaryDirectory(prefix='pack-v166.', dir=out) as temporary:
    stage = Path(temporary)
    image = stage / 'boot.img'
    menu = stage / 'unixnu.toml'
    menu.write_bytes(config)
    shutil.copyfile(template, image)
    volume = f'{image}@@{offset}'
    for local, location in ((native, helpers['KERNEL']), (menu, helpers['TOML'])):
        subprocess.run(['mcopy', '-o', '-i', volume, local, location], check=True)
    with image.open('r+b') as stream:
        os.fsync(stream.fileno())
    os.link(image, candidate)
print(f'Packed Thor v166, {command_size} boot argument bytes: {candidate}', flush=True)
