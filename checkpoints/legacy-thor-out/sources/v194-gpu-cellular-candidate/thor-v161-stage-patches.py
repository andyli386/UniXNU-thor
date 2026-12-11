import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / 'v160-submit-cellular'
PATCH_DIR = ROOT / 'v161-patches'
MANIFEST = PATCH_DIR / 'sources.json'
SCOPES = {
    'xnu': 'build-tree/.cache/xnu-work',
    'adreno': 'device/drivers/PongAdreno',
    'power': 'device/drivers/PongPower',
    'ufs': 'device/drivers/NativeUfs',
}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def verify(directory, entries):
    for relative, expected in entries.items():
        if checksum(directory / relative) != expected:
            raise SystemExit(f'Unexpected source identity: {directory / relative}')


def apply(directory, patches):
    for patch in patches:
        command = ['git', '-C', str(directory), 'apply', '--whitespace=error']
        subprocess.run(command + ['--check', str(patch)], check=True)
        subprocess.run(command + [str(patch)], check=True)


def prepare(plan):
    manifest = {}
    for scope, names in plan.items():
        directory = PREVIOUS / SCOPES[scope]
        patches = [PATCH_DIR / Path(name).name for name in names]
        files = set()
        for patch in patches:
            files.update(re.findall(r'^(?:--- a/|\+\+\+ b/)(.+)$', patch.read_text(), re.M))
        if not files:
            raise SystemExit(f'No applicable source files in {scope}')
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            test = Path(temp)
            before = {}
            for name in sorted(files):
                if Path(name).is_absolute() or '..' in Path(name).parts:
                    raise SystemExit(f'Unexpected patch filename: {name}')
                before[name] = checksum(directory / name)
                if before[name] is not None:
                    dst = test / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(directory / name, dst)
            apply(test, patches)
            manifest[scope] = {
                'before': before,
                'after': {name: checksum(test / name) for name in before},
                'patches': {p.name: checksum(p) for p in patches},
            }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    print('Verified v161 patches on independent copies of the v160 sources.')


def stage(scope, manifest):
    directory = ROOT / SCOPES[scope]
    if directory.resolve(strict=True) != directory:
        raise SystemExit(f'Expected an isolated source directory: {directory}')
    entry = manifest[scope]
    verify(PATCH_DIR, entry['patches'])
    paths = [PATCH_DIR / name for name in entry['patches']]
    if scope == 'xnu':
        verify(directory, entry['before'])
        apply(directory, paths)
    elif any(checksum(directory / name) != result for name, result in entry['after'].items()):
        verify(directory, entry['before'])
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            test = Path(temp)
            for name, digest in entry['before'].items():
                if digest is not None:
                    (test / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(directory / name, test / name)
            apply(test, paths)
            verify(test, entry['after'])
            for name, digest in entry['after'].items():
                target = directory / name
                if digest is None:
                    target.unlink()
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    (test / name).replace(target)
    verify(directory, entry['after'])
    print(f'Applied v161 {scope} patches to the isolated source tree.', flush=True)


if sys.argv[1] == '--prepare':
    prepare(json.loads((PATCH_DIR / 'plan.json').read_text()))
else:
    manifest = json.loads(MANIFEST.read_text())
    for scope in sys.argv[1:]:
        stage(scope, manifest)
