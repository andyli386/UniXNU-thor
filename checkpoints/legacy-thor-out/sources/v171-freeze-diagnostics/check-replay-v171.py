import hashlib
from pathlib import Path
import difflib
import json
import shutil
import subprocess
import tempfile
import sys

out = Path(__file__).resolve().parent
previous = out.parent / 'v170-session-progress'
work = previous / 'build-tree/.cache/xnu-work'
steps = [('v163-patches','xnu'), ('v162-patches','xnu'), ('v161-patches','xnu'),
         ('v160-patches','xnu'), ('v159-patches','xnu'), ('v158-patches','xnu'), ('patches',None)]
display = json.loads((out / 'v170-patches/display-source-hashes.json').read_text())
sources = {display['file']}
for folder, scope in steps:
    manifest = json.loads((out / folder / 'sources.json').read_text())
    entry = manifest[scope] if scope else manifest
    sources.update(entry['before'])
    sources.update(entry['after'])
with tempfile.TemporaryDirectory(prefix='v171-stock-smoke.', dir=out) as folder:
    shadow = Path(folder)
    shadow_work = shadow / 'build-tree/.cache/xnu-work'
    shadow_work.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(shadow_work)], check=True)
    for folder, _ in steps + [('v170-patches', None)]:
        (shadow / folder).symlink_to(out / folder)
    shutil.copy2(out / 'rewind-xnu.py', shadow / 'rewind-xnu.py')
    for rel in sources:
        if not (work / rel).exists():
            continue
        dest = shadow_work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work / rel, dest)
    subprocess.run([sys.executable, '-I', str(shadow / 'rewind-xnu.py'), '--restore-times'], check=True)
    source = shadow_work / display['file']
    shutil.copy2(work / display['file'], source)
    patch = out / 'v170-patches/0001-thor-disable-interaction-mmio-by-default.patch'
    subprocess.run(['git', '-C', str(shadow_work), 'apply', '--reverse', str(patch)], check=True)
    subprocess.run([sys.executable, '-I', str(out / 'v170-patches/apply-display.py'), str(shadow_work)], check=True)
    before = source.read_text()
    after = before.replace('Opt-in interaction diagnostics publish', 'Opt-in interaction diagnostics make available', 1)
    assert before != after
    diff = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                'a/' + display['file'], 'b/' + display['file'])
    sample = shadow / 'smoke-test.patch'
    sample.write_text(''.join(diff))
    # Keep the staging helper at the production depth so it resolves the real v170 read-only baseline.
    with tempfile.TemporaryDirectory(prefix='v171-overlay-helper.', dir=out) as pool:
        helper = Path(pool) / 'apply-xnu.py'
        shutil.copy2(out / 'v171-patches/apply-xnu.py', helper)
        subprocess.run([sys.executable, '-I', str(helper), '--stage', str(sample)], check=True)
        subprocess.run([sys.executable, '-I', str(helper), str(shadow_work)], check=True)
        assert source.read_text() == after
assert hashlib.sha256((work / display['file']).read_bytes()).hexdigest() == display['after_sha256']
print('v171 isolated rewind, inherited DPU replay, and staged XNU overlay smoke passed.')
