import hashlib
import json
import subprocess
from pathlib import Path

out = Path(__file__).resolve().parent
if not (out / 'core/baseline.ready').is_file():
    raise SystemExit('Baseline compilation is not complete')
work = out / 'build-tree/.cache/xnu-work'
steps = [('v160-patches', 'xnu'), ('v159-patches', 'xnu'), ('v158-patches', 'xnu'), ('patches', None)]
times = {}

def verify(folder, entries):
    for name, expected in entries.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Unexpected replay baseline {folder / name}')

for folder, scope in steps:
    patches = out / folder
    doc = json.loads((patches / 'sources.json').read_text())
    data = doc[scope] if scope else doc
    verify(work, data['after'])
    verify(patches, data['patches'])
    for relative, checksum in data['after'].items():
        stat = (work / relative).stat()
        times.setdefault(relative, [checksum, stat.st_atime_ns, stat.st_mtime_ns])
    for patch in reversed(tuple(data['patches'])):
        command = ['git', '-C', str(work), 'apply', '--reverse']
        subprocess.run(command + ['--check', str(patches / patch)], check=True)
        subprocess.run(command + [str(patches / patch)], check=True)
    verify(work, data['before'])
(out / 'source-times-v161.json').write_text(json.dumps(times) + '\n')
