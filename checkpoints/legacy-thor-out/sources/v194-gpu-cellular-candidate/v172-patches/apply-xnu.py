import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

staging = Path(__file__).resolve().parent
baseline = staging.parents[1] / 'v171-freeze-diagnostics/build-tree/.cache/xnu-work'

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def confined_file(root, relative):
    path = root / relative
    if not path.is_relative_to(root) or path.resolve(strict=True) != path or not path.is_file():
        raise SystemExit(f'Expected a regular overlay file inside {root}: {relative}')
    return path

def git_apply(tree, args):
    return subprocess.run(['git', '-C', str(tree), 'apply', *args], check=True, stdout=subprocess.PIPE).stdout

def stage(patch_paths):
    manifest = staging / 'xnu.json'
    if manifest.exists():
        raise SystemExit(f'An XNU overlay is already staged at {manifest}')
    records = {}
    files = set()
    for patch in patch_paths:
        if patch.name in records or (staging / patch.name).exists():
            raise SystemExit(f'Duplicate or previously staged patch: {patch.name}')
        stats = git_apply(baseline, ['--numstat', '-z', str(patch)])
        if not stats or not stats.endswith(b'\0'):
            raise SystemExit(f'Empty XNU patch: {patch}')
        for record in stats[:-1].split(b'\0'):
            _, _, name = record.split(b'\t', 2)
            files.add(name.decode())
        records[patch.name] = sha256(patch)
    before = {}
    with tempfile.TemporaryDirectory(prefix='stage-xnu.', dir=staging) as folder:
        shadow = Path(folder)
        subprocess.run(['git', 'init', '-q', str(shadow)], check=True)
        for relative in sorted(files):
            source = confined_file(baseline, relative)
            before[relative] = sha256(source)
            target = shadow / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        for patch in patch_paths:
            git_apply(shadow, ['--check', '--whitespace=error', str(patch)])
            git_apply(shadow, ['--whitespace=error', str(patch)])
        after = {relative: sha256(confined_file(shadow, relative)) for relative in before}
    if before == after:
        raise SystemExit('Staged XNU sources are identical to v171')
    for patch in patch_paths:
        target = staging / patch.name
        shutil.copy2(patch, target)
        if sha256(target) != records[patch.name]:
            raise SystemExit(f'Staged XNU patch hash mismatch: {patch.name}')
    manifest.write_text(json.dumps({'patches': records, 'before': before, 'after': after}, indent=2) + '\n')
    print(f'Validated and staged XNU overlay for {len(before)} modified files: {manifest}', flush=True)

def apply(work):
    expected = json.loads((staging / 'xnu.json').read_text())
    for relative, digest in expected['before'].items():
        if sha256(confined_file(work, relative)) != digest:
            raise SystemExit(f'Unexpected XNU source before v172 overlay: {relative}')
    for name, digest in expected['patches'].items():
        patch = confined_file(staging, name)
        if sha256(patch) != digest:
            raise SystemExit(f'Unexpected v172 overlay hash: {name}')
        git_apply(work, ['--check', '--whitespace=error', str(patch)])
        git_apply(work, ['--whitespace=error', str(patch)])
    for relative, digest in expected['after'].items():
        if sha256(confined_file(work, relative)) != digest:
            raise SystemExit(f'Unexpected XNU source after v172 overlay: {relative}')
    print('Verified and applied v172 XNU overlay', flush=True)

if sys.argv[1] == '--stage':
    if len(sys.argv) < 3:
        raise SystemExit('Pass at least one XNU patch built against v171')
    stage([Path(arg).resolve(strict=True) for arg in sys.argv[2:]])
else:
    apply(Path(sys.argv[1]).resolve(strict=True))
