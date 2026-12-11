import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parents[1]
adreno = out / 'device/drivers/PongAdreno'
old = out.parent / 'v167-frame-pipeline' / 'device/drivers/PongAdreno'
previous = out / 'v168-patches'
old_record = json.loads((out / 'v167-patches/integrated-sources.json').read_text())
previous_record = json.loads((previous / 'integrated-sources.json').read_text())
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
for relative, expected in previous_record.items():
    assert digest(adreno / relative) == expected
names = ('gpu168-bofree-irq-recheck', 'gpu168-demand-spare')
records = [json.loads((previous / f'{name}.json').read_text()) for name in names]
for name, record in zip(names, records):
    assert digest(previous / f'{name}.patch') == record['patch']
files = set().union(*(set(record['before']) for record in records))
with tempfile.TemporaryDirectory(dir=out / 'v169-patches') as temp:
    work = Path(temp)
    for path in files:
        dest = work / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adreno / path, dest)
    for name in names:
        patch = previous / f'{name}.patch'
        cmd = ['git', '-C', str(work), 'apply', '--reverse', '--whitespace=error']
        subprocess.run([*cmd, '--check', str(patch)], check=True)
        subprocess.run([*cmd, str(patch)], check=True)
    for path in files:
        assert digest(work / path) == digest(old / path), path
    for path in files:
        (work / path).replace(adreno / path)
new_record = {relative: digest(adreno / relative) for relative in set(old_record) | files}
for path, expected in old_record.items():
    assert new_record[path] == expected, path
manifest = out / 'v169-patches/integrated-sources.json'
manifest.write_text(json.dumps(new_record, indent=2, sort_keys=True) + '\n')
markers = out / 'kernel-markers.txt'
assert 'PONG GPU PREWARM V168:' in markers.read_text()
assert 'irq_recheck_skips=%u' in markers.read_text()
markers.write_text('\n'.join(line for line in markers.read_text().splitlines()
                            if 'PONG GPU PREWARM V168:' not in line and line != 'irq_recheck_skips=%u') + '\n')
print('Reversed both v168 BO overlays; changed source files match v167 exactly.', flush=True)
