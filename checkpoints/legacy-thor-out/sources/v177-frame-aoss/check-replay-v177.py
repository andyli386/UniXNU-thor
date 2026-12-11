from pathlib import Path
import difflib
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

out = Path(__file__).resolve().parent
previous = out.parent / 'v176-switcher-guard'
work = previous / 'build-tree/.cache/xnu-work'
clone = out / 'build-tree/.cache/xnu-work'
steps = [
    ('patches', None),
    ('v158-patches', 'xnu'),
    ('v159-patches', 'xnu'),
    ('v160-patches', 'xnu'),
    ('v161-patches', 'xnu'),
    ('v162-patches', 'xnu'),
    ('v163-patches', 'xnu'),
]
display = json.loads((out / 'v170-patches/display-source-hashes.json').read_text())
swipe = json.loads((out / 'v171-patches/xnu.json').read_text())
stability = json.loads((out / 'v172-patches/xnu.json').read_text())
sources = {display['file'], *swipe['before'], *swipe['after'], *stability['before'], *stability['after']}
for folder, scope in steps:
    manifest = json.loads((out / folder / 'sources.json').read_text())
    record = manifest[scope] if scope else manifest
    sources.update(record['before'])
    sources.update(record['after'])

newer = []
for version in (173, 174, 175, 176):
    name = f'v{version}-patches'
    manifest = out / name / 'xnu.json'
    if manifest.is_file():
        record = json.loads(manifest.read_text())
        sources.update(record['before'])
        sources.update(record['after'])
        newer.append(name)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check_hashes(root, hashes):
    for relative, expected in hashes.items():
        if digest(root / relative) != expected:
            raise SystemExit(f'Unexpected sha256 for {root / relative}')

def git_apply(root, patch):
    for options in (['--check'], []):
        subprocess.run(['git', '-C', str(root), 'apply', '--whitespace=error', *options, str(patch)],
                       check=True)

hashes = {rel: digest(work / rel) for rel in sources}
check_hashes(clone, hashes)
with tempfile.TemporaryDirectory(prefix='v177-stock-replay.', dir=out) as folder:
    shadow = Path(folder)
    shadow_work = shadow / 'build-tree/.cache/xnu-work'
    shadow_work.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(shadow_work)], check=True)
    for name in [step[0] for step in steps] + ['v170-patches', 'v171-patches', 'v172-patches'] + newer:
        (shadow / name).symlink_to(out / name)
    shutil.copy2(out / 'rewind-xnu.py', shadow / 'rewind-xnu.py')
    for relative in sources:
        dest = shadow_work / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work / relative, dest)
    subprocess.run([sys.executable, '-I', str(shadow / 'rewind-xnu.py'), '--restore-times'], check=True)
    for name, scope in steps:
        directory = out / name
        manifest = json.loads((directory / 'sources.json').read_text())
        record = manifest[scope] if scope else manifest
        check_hashes(shadow_work, record['before'])
        check_hashes(directory, record['patches'])
        for patch in record['patches']:
            git_apply(shadow_work, directory / patch)
        check_hashes(shadow_work, record['after'])
    helpers = ['v170-patches/apply-display.py', 'v171-patches/apply-xnu.py', 'v172-patches/apply-xnu.py']
    helpers.extend(f'{name}/apply-xnu.py' for name in newer)
    for helper in helpers:
        subprocess.run([sys.executable, '-I', str(out / helper), str(shadow_work)], check=True)
    check_hashes(shadow_work, hashes)
    before = (shadow_work / display['file']).read_text()
    anchor = 'Opt-in interaction diagnostics publish'
    assert anchor in before
    after = before.replace(anchor, 'Opt-in interaction diagnostics make available', 1)
    patch = shadow / 'smoke-test.patch'
    patch.write_text(''.join(difflib.unified_diff(before.splitlines(keepends=True),
                                                 after.splitlines(keepends=True),
                                                 'a/' + display['file'], 'b/' + display['file'])))
    with tempfile.TemporaryDirectory(prefix='v177-overlay-helper.', dir=out) as staging:
        helper = Path(staging) / 'apply-xnu.py'
        shutil.copy2(out / 'v177-patches/apply-xnu.py', helper)
        subprocess.run([sys.executable, '-I', str(helper), '--stage', str(patch)], check=True)
        subprocess.run([sys.executable, '-I', str(helper), str(shadow_work)], check=True)
        assert (shadow_work / display['file']).read_text() == after
check_hashes(work, hashes)
check_hashes(clone, hashes)
print(f'v177 stock rewind/replay and new-overlay smoke passed ({len(sources)} verified sources).')
