import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

patches = Path(__file__).resolve().parent
out = patches.parent
adreno = out / 'device/drivers/PongAdreno'
assert adreno.resolve(strict=True) == adreno
record = json.loads((patches / 'source-hashes.json').read_text())
patch = patches / 'gpu166-indexed-import-cache.patch'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(patch) == record['patch']
assert set(record['before']) == set(record['after'])
assert set(record['after']) == {'submit/NativeAdrenoCpu.cpp', 'submit/NativeAdrenoMemory.cpp',
                               'submit/NativeAdrenoMemory.h'}
with tempfile.TemporaryDirectory(dir=patches) as directory:
    stage = Path(directory)
    for relative, expected in record['before'].items():
        assert sha(adreno / relative) == expected
        destination = stage / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adreno / relative, destination)
    args = ['git', '-C', str(stage), 'apply', '--whitespace=error']
    subprocess.run([*args, '--check', str(patch)], check=True)
    subprocess.run([*args, str(patch)], check=True)
    for relative, expected in record['after'].items():
        assert sha(stage / relative) == expected
    for relative in record['after']:
        (stage / relative).replace(adreno / relative)
wait = adreno / 'submit/NativeAdrenoPublish.cpp'
manifest = {**record['after'], 'submit/NativeAdrenoPublish.cpp': sha(wait)}
(patches / 'integrated-sources.json').write_text(json.dumps(manifest, indent=2) + '\n')
print('Integrated GPU cache fast path and generation-safe wait sources.', flush=True)
