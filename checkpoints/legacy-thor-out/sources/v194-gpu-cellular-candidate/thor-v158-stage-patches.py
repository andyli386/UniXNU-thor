import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply_patch(directory, patch):
    command = ['git', '-C', str(directory), 'apply', '--whitespace=error']
    subprocess.run(command + ['--check', str(patch)], check=True)
    subprocess.run(command + [str(patch)], check=True)


def verify(directory, expected):
    for relative, checksum in expected.items():
        if digest(directory / relative) != checksum:
            raise SystemExit(f'Source checksum differs: {directory / relative}')


out = Path(__file__).resolve().parent
original = out.parent / 'v157-switcher-timeline'
patches = out / 'v158-patches'
xnu = out / 'build-tree/.cache/xnu-work'
adreno = out / 'device/drivers/PongAdreno'
manifest_path = patches / 'sources.json'
sources = {
    'xnu': ('build-tree/.cache/xnu-work', (
        'v158-switcher-producer-xnu.patch', 'v158-switcher-producer-arm-gating.patch',
        'thor-modem-prereqs-v158.patch',
    )),
    'adreno': ('device/drivers/PongAdreno', ('v158-adreno-producer.patch',)),
}

if sys.argv[1:] == ['--verify-baseline']:
    v157 = json.loads((out / 'patches/sources.json').read_text())
    verify(original / sources['xnu'][0], v157['after'])
    manifest = {}
    for name, (directory, files) in sources.items():
        with tempfile.TemporaryDirectory(dir=out) as temp:
            trial = Path(temp)
            before = {}
            for filename in files:
                patch = patches / filename
                relatives = re.findall(r'^--- a/(.+)$', patch.read_text(), flags=re.M)
                if not relatives:
                    raise SystemExit(f'No modified paths in {patch}')
                for relative in relatives:
                    if Path(relative).is_absolute() or '..' in Path(relative).parts:
                        raise SystemExit(f'Invalid patch path in {patch}')
                    if relative in before:
                        continue
                    target = trial / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(original / directory / relative, target)
                    before[relative] = digest(target)
                apply_patch(trial, patch)
            manifest[name] = {
                'before': before,
                'after': {relative: digest(trial / relative) for relative in before},
                'patches': {filename: digest(patches / filename) for filename in files},
            }
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    print('Checked v158 patches against the exact v157 baseline', flush=True)
    sys.exit(0)

scope = 'adreno' if sys.argv[1:] == ['--driver'] else 'xnu'
target = adreno if scope == 'adreno' else xnu
if (scope == 'xnu' and Path(sys.argv[1]).resolve(strict=True) != xnu) or target.resolve(strict=True) != target:
    raise SystemExit('Expected an isolated source tree')
entry = json.loads(manifest_path.read_text())[scope]
verify(patches, entry['patches'])
if scope == 'xnu' or any(digest(target / relative) != checksum for relative, checksum in entry['after'].items()):
    verify(target, entry['before'])
    if scope == 'adreno':
        with tempfile.TemporaryDirectory(dir=out) as temp:
            trial = Path(temp)
            for relative in entry['before']:
                path = trial / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target / relative, path)
            for filename in sources[scope][1]:
                apply_patch(trial, patches / filename)
            verify(trial, entry['after'])
            for relative in entry['after']:
                (trial / relative).replace(target / relative)
    else:
        for filename in sources[scope][1]:
            apply_patch(target, patches / filename)
verify(target, entry['after'])
if scope == 'xnu':
    header = out / 'runtime/thor_metal_pool_payload.h'
    bridge = out / 'runtime/PongMetalBridge.dylib'
    if not bridge.is_file() or header.read_text().count(str(bridge)) != 1:
        raise SystemExit('Metal payload header does not point to the staged signed bridge')
    shutil.copyfile(header, target / 'bsd/kern/thor_metal_pool_payload.h')
print(f'Applied and verified v158 {scope} sources', flush=True)
