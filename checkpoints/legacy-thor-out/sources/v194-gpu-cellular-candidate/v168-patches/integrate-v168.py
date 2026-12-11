import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

patches = Path(__file__).resolve().parent
out = patches.parent
adreno = out / 'device/drivers/PongAdreno'
assert adreno.resolve(strict=True) == adreno
prior = json.loads((out / 'v167-patches/integrated-sources.json').read_text())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def apply(stage, patch):
    args = ['git', '-C', str(stage), 'apply', '--whitespace=error']
    subprocess.run([*args, '--check', str(patch)], check=True)
    subprocess.run([*args, str(patch)], check=True)

def copy_sources(files, directory):
    for path in files:
        dest = directory / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adreno / path, dest)

assert len(sys.argv) == 3
inputs = []
all_files = set()
for name in sys.argv[1:]:
    patch = (patches / name).resolve(strict=True)
    assert patch.parent == patches
    record = json.loads(patch.with_suffix('.json').read_text())
    assert sha(patch) == record['patch']
    assert set(record['before']) == set(record['after'])
    for name, expected in record['before'].items():
        path = Path(name)
        assert path.parts[0] == 'submit' and '..' not in path.parts
        assert sha(adreno / path) == expected
    with tempfile.TemporaryDirectory(dir=patches) as directory:
        stage = Path(directory)
        copy_sources(record['before'], stage)
        apply(stage, patch)
        for name, expected in record['after'].items():
            assert sha(stage / name) == expected
    inputs.append(patch)
    all_files.update(record['before'])
for name, expected in prior.items():
    assert sha(adreno / name) == expected

with tempfile.TemporaryDirectory(dir=patches) as directory:
    stage = Path(directory)
    copy_sources(all_files, stage)
    for patch in inputs:
        apply(stage, patch)
    combined = {**prior, **{name: sha(stage / name) for name in all_files}}
    for file in all_files:
        (stage / file).replace(adreno / file)
(patches / 'integrated-sources.json').write_text(json.dumps(combined, indent=2) + '\n')
print('Verified and integrated independent BO latency fixes.', flush=True)
