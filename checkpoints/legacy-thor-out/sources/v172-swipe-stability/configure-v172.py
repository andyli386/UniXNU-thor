from pathlib import Path
import os
import json
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v171-freeze-diagnostics'
if not (out / 'baseline-copy.ready').is_file():
    raise SystemExit('Wait for the baseline copy.')
if (out / 'isolation.ready').exists():
    raise SystemExit('The v172 baseline is already configured.')

def write(relative, source):
    path = out / relative
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

def rewrite(relative, source, edits):
    for old, new in edits:
        if old not in source:
            raise SystemExit(f'Missing anchor {old!r} for {relative}')
        source = source.replace(old, new)
    write(relative, source)

def clone(old, new, edits):
    rewrite(new, (previous / old).read_text(), edits)

work = out / 'build-tree/.cache/xnu-work'
for relative in (
    'device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs',
    'device/drivers/PongPower', 'device/scripts/build-xnu-ipados18.sh',
    'build-tree/.cache/xnu-work', 'build-tree/.cache/xnu-work/.git/objects',
    'build-tree/build',
    'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
):
    path = out / relative
    if path.resolve(strict=True) != path or path.samefile(previous / relative):
        raise SystemExit(f'Expected a separate v172 copy at {path}')
for confined in ('device', 'build-tree', 'runtime'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v171: {path}')
git_env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
git = subprocess.check_output(
    ['git', '-C', str(work), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    text=True, env=git_env,
).strip()
if Path(git).resolve(strict=True) != work / '.git' or (work / '.git/objects/info/alternates').exists():
    raise SystemExit('XNU git metadata or objects are shared.')

header = 'runtime/thor_metal_pool_payload.h'
runtime = (out / header).read_text()
if runtime.count(str(previous) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two inherited runtime payload paths.')
rewrite(header, runtime, [(str(previous) + '/runtime/', str(out) + '/runtime/')])

(out / 'v172-patches').mkdir(exist_ok=True)
clone('v171-patches/apply-xnu.py', 'v172-patches/apply-xnu.py', [
    ("v170 = staging.parents[1] / 'v170-session-progress/build-tree/.cache/xnu-work'",
     f"baseline = staging.parents[1] / '{previous.name}/build-tree/.cache/xnu-work'"),
    ('git_apply(v170,', 'git_apply(baseline,'),
    ('confined_file(v170,', 'confined_file(baseline,'),
    ('identical to v170', 'identical to v171'),
    ('against v170', 'against v171'),
    ('v171 overlay', 'v172 overlay'),
    ('v171 XNU overlay', 'v172 XNU overlay'),
])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v171.py', 'rebase-derived-v172.py', [
    ("'v170-session-progress'", repr(previous.name)),
    ('retains a v170 path', 'retains a v171 path'),
])
clone('pack-v171.py', 'pack-v172.py', [
    ("candidate = out / 'boot-thor-unixnu-v171-freeze-diagnostics.img'",
     "candidate = out / 'boot-thor-unixnu-v172-swipe-stability.img'"),
    ("previous = out.parent / 'v170-session-progress'", f"previous = out.parent / '{previous.name}'"),
    ("template = previous / 'boot-thor-unixnu-v170-session-progress.img'",
     "template = previous / 'boot-thor-unixnu-v171-freeze-diagnostics.img'"),
    ('config = config.replace(old_title, b\'[ui]\\ntitle = "Thor v171 Freeze Diagnostics"\')',
     'config = config.replace(old_title, b\'[ui]\\ntitle = "Thor v172 Swipe Stability"\')'),
    ('title = "Thor v170 Session Progress"', 'title = "Thor v171 Freeze Diagnostics"'),
    ('pack-v171.', 'pack-v172.'),
    ('kernel matches v170.', 'kernel matches v171.'),
    ('Readback verified for Thor v171', 'Readback verified for Thor v172'),
])
clone('run-v171.sh', 'run-v172.sh', [
    ('v170-session-progress', previous.name),
    ('v171.py', 'v172.py'),
    ('verify-v171-kernel.py', 'verify-v172-kernel.py'),
])
clone('temporary-boot-v171.sh', 'temporary-boot-v172.sh', [
    (previous.name, out.name), ('v171', 'v172'),
])
clone('build-and-boot-v171.sh', 'build-and-boot-v172.sh', [
    (previous.name, out.name), ('temporary-boot-v171', 'temporary-boot-v172'), ('run-v171.sh', 'run-v172.sh'),
])

rewind = (previous / 'rewind-xnu.py').read_text()
reverse_addition = '''latest_dir = root / 'v171-patches'
latest = json.loads((latest_dir / 'xnu.json').read_text())
verify(work, latest['after'])
verify(latest_dir, latest['patches'])
for relative, checksum in latest['after'].items():
    stat = (work / relative).stat()
    times[relative] = [checksum, stat.st_atime_ns, stat.st_mtime_ns]
for patch in reversed(tuple(latest['patches'])):
    command = ['git', '-C', str(work), 'apply', '--reverse']
    subprocess.run(command + ['--check', str(latest_dir / patch)], check=True)
    subprocess.run(command + [str(latest_dir / patch)], check=True)
verify(work, latest['before'])

'''
rewrite('rewind-xnu.py', rewind, [
    ("display_dir = root / 'v170-patches'", reverse_addition + "display_dir = root / 'v170-patches'"),
    ("times[relative] = [display['after_sha256'], stat.st_atime_ns, stat.st_mtime_ns]",
     "times.setdefault(relative, [display['after_sha256'], stat.st_atime_ns, stat.st_mtime_ns])"),
])

builder = 'device/scripts/build-xnu-ipados18.sh'
rewrite(builder, (out / builder).read_text(), [
    ('python3 "$ROOT/../v171-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi\nBOOT_PROGRESS=',
     '''python3 "$ROOT/../v171-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
if [ -s "$ROOT/../v172-patches/xnu.json" ]; then
  python3 "$ROOT/../v172-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])

clone('verify-v171-kernel.py', 'verify-v172-kernel.py', [
    ('v171 did not build with the proven v170', 'v172 did not build with the proven v171'),
    ('byte-identical v170 source', 'byte-identical v171 source'),
    ('v171 linkage', 'v172 linkage'),
    ("patches = out / 'v171-patches'",
     "inherited = json.loads((out / 'v171-patches/xnu.json').read_text())['after']\npatches = out / 'v172-patches'"),
    ("expected = {display['file']: display['after_sha256'], **extra_sources}",
     "expected = {display['file']: display['after_sha256'], **inherited, **extra_sources}"),
    ("""if device_manifest.is_file():
    for relative, sha256 in json.loads(device_manifest.read_text()).items():""",
     """device_sources = json.loads(device_manifest.read_text()) if device_manifest.is_file() else {}
for relative, sha256 in device_sources.items():"""),
    ("""        if digest(out / 'device' / relative).hex() != sha256:
            raise SystemExit(f'The compiled device source differs from the verified patch: {relative}')""",
     """    path = out / 'device' / relative
    if path.resolve(strict=True) != path or not path.is_relative_to(out / 'device') or digest(path).hex() != sha256:
        raise SystemExit(f'The compiled device source differs from the verified patch: {relative}')"""),
    ("""for subsystem, relative in (""", """tracked = ("""),
    ("""    ('osfmk', 'osfmk/arm64/arm_vm_init.c'),
):
    path =""",
     """    ('osfmk', 'osfmk/arm64/arm_vm_init.c'),
)
tracked_sources = dict((relative, subsystem) for subsystem, relative in tracked)
for relative in extra_sources:
    if Path(relative).suffix in {'.c', '.cpp'}:
        tracked_sources.setdefault(relative, relative.split('/', 1)[0])
for relative, subsystem in tracked_sources.items():
    path ="""),
    ("""    if digest(adreno / relative).hex() != digest_hex:""",
     """    expected_digest = device_sources.get('drivers/PongAdreno/' + relative, digest_hex)
    if digest(adreno / relative).hex() != expected_digest:"""),
])

(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v172.sh', 'temporary-boot-v172.sh', 'build-and-boot-v172.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print('v172 baseline configured.')
