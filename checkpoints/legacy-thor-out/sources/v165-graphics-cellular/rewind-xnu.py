from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path(__file__).resolve().parent
work = root / 'build-tree/.cache/xnu-work'
steps = [('v164-patches','xnu'), ('v163-patches','xnu'), ('v162-patches','xnu'), ('v161-patches','xnu'), ('v160-patches','xnu'), ('v159-patches','xnu'),
         ('v158-patches','xnu'), ('patches',None)]
times = {}

def verify(folder, entries):
    for name, expected in entries.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Unexpected baseline for {folder / name}')

for folder, scope in steps:
    sources = root / folder
    manifest = json.loads((sources / 'sources.json').read_text())
    record = manifest[scope] if scope else manifest
    verify(work, record['after'])
    verify(sources, record['patches'])
    for relative, checksum in record['after'].items():
        st = (work / relative).stat()
        times.setdefault(relative, [checksum, st.st_atime_ns, st.st_mtime_ns])
    for patch in reversed(tuple(record['patches'])):
        cmd = ['git', '-C', str(work), 'apply', '--reverse']
        subprocess.run(cmd + ['--check', str(sources / patch)], check=True)
        subprocess.run(cmd + [str(sources / patch)], check=True)
    verify(work, record['before'])
if '--restore-times' in sys.argv:
    (root / 'source-times-v161.json').write_text(json.dumps(times) + '\n')
print('Verified and rewound known XNU overlays for replay.', flush=True)
