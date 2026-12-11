import hashlib
import json
import subprocess
import sys
from pathlib import Path


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


out = Path(__file__).resolve().parent
work = Path(sys.argv[1]).resolve(strict=True)
if work != (out / 'build-tree/.cache/xnu-work').resolve():
    raise SystemExit('expected the isolated v157 XNU work tree')
manifest = json.loads((out / 'patches/sources.json').read_text())
for name, expected in manifest['before'].items():
    if file_hash(work / name) != expected:
        raise SystemExit(f'v156 baseline differs after build preparation: {name}')
for name, expected in manifest['patches'].items():
    patch = out / 'patches' / name
    if file_hash(patch) != expected:
        raise SystemExit(f'v157 patch differs: {name}')
    command = ['git', '-C', str(work), 'apply', '--whitespace=error']
    subprocess.run(command + ['--check', str(patch)], check=True)
    subprocess.run(command + [str(patch)], check=True)
for name, expected in manifest['after'].items():
    if file_hash(work / name) != expected:
        raise SystemExit(f'v157 source differs from tested result: {name}')
print('Applied and verified exact v157 switcher sources', flush=True)
