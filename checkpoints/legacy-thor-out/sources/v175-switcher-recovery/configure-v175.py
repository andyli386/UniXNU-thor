from pathlib import Path
import hashlib
import json
import os
import re
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v174-cellular'
work = out / 'build-tree/.cache/xnu-work'
if not (out / 'baseline-copy.ready').is_file() or (out / 'isolation.ready').exists():
    raise SystemExit('Expected a completed, unconfigured baseline clone.')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def isolated(relative):
    path = out / relative
    if path.resolve(strict=True) != path or path.samefile(previous / relative):
        raise SystemExit(f'Expected a separate v175 copy at {path}')
    return path

def write(relative, source):
    path = out / relative
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

def clone(old, new, edits):
    source = (previous / old).read_text()
    for anchor, replacement in edits:
        if anchor not in source:
            raise SystemExit(f'Missing anchor {anchor!r} for {new}')
        source = source.replace(anchor, replacement)
    write(new, source)

def rename_revision(source, revisions):
    pattern = '|'.join(re.escape(term) for term in sorted(revisions, key=len, reverse=True))
    return re.sub(pattern, lambda match: revisions[match[0]], source)

for relative in (
    'device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs', 'device/drivers/PongPower',
    'device/scripts/build-xnu-ipados18.sh', 'build-tree/.cache/xnu-work', 'build-tree/.cache/xnu-work/.git/objects',
    'build-tree/build', 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
):
    isolated(relative)
for confined in ('device', 'build-tree', 'runtime', 'v172-patches', 'v173-patches', 'v174-patches'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v174: {path}')
git_env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
git = subprocess.check_output(
    ['git', '-C', str(work), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    text=True, env=git_env,
).strip()
if Path(git).resolve(strict=True) != work / '.git' or (work / '.git/objects/info/alternates').exists():
    raise SystemExit('XNU git metadata or objects are shared.')

console = out / 'v172-patches/console'
for name, checksum in json.loads((console / 'SHA256.json').read_text()).items():
    path = isolated('v172-patches/console/' + name)
    if digest(path) != checksum:
        raise SystemExit(f'Unexpected signed console payload at {path}')
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(console / 'libpong-console-v172.dylib')], check=True)
inherited_header = isolated('build-tree/.cache/xnu-work/bsd/kern/thor_console_v172_payload.h')
if inherited_header.read_bytes() != (console / inherited_header.name).read_bytes():
    raise SystemExit('The compiled v172 console header does not match the retained payload.')

checksums = {}
for layer in ('v173-patches', 'v174-patches'):
    checksums.update(json.loads(isolated(layer + '/device.json').read_text()))
for relative, checksum in checksums.items():
    path = isolated('device/' + relative)
    if digest(path) != checksum or digest(previous / 'device' / relative) != checksum:
        raise SystemExit(f'Unexpected inherited v174 device source {path}')

path = isolated('runtime/thor_metal_pool_payload.h')
runtime = path.read_text()
if runtime.count(str(previous) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two baseline runtime payload paths.')
path.write_text(runtime.replace(str(previous) + '/runtime/', str(out) + '/runtime/'))

(out / 'v175-patches').mkdir(exist_ok=True)
clone('v174-patches/apply-xnu.py', 'v175-patches/apply-xnu.py', [
    ('v174 overlay', 'v175 overlay'),
    ('v174 XNU overlay', 'v175 XNU overlay'),
    ('identical to v173', 'identical to v174'),
    ('against v173', 'against v174'),
    ('v173-swipe-recovery', previous.name),
])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v174.py', 'rebase-derived-v175.py', [
    ("'v173-swipe-recovery'", repr(previous.name)),
    ('retains a v173 path', 'retains a v174 path'),
])
pack = rename_revision((previous / 'pack-v174.py').read_text(), {
    'boot-thor-unixnu-v174-cellular.img': 'boot-thor-unixnu-v175-switcher-recovery.img',
    'boot-thor-unixnu-v173-swipe-recovery.img': 'boot-thor-unixnu-v174-cellular.img',
    'v173-swipe-recovery': previous.name,
    'title = "Thor v174 Cellular"': 'title = "Thor v175 Switcher Recovery"',
    'title = "Thor v173 Swipe Recovery"': 'title = "Thor v174 Cellular"',
    'pack-v174.': 'pack-v175.',
    'kernel matches v173.': 'kernel matches v174.',
    'Readback verified for Thor v174': 'Readback verified for Thor v175',
    'v174-patches/boot-args.txt': 'v175-patches/boot-args.txt',
})
write('pack-v175.py', pack)
clone('run-v174.sh', 'run-v175.sh', [
    ('v173-swipe-recovery', previous.name),
    ('rebase-derived-v174.py', 'rebase-derived-v175.py'),
    ('verify-v174-kernel.py', 'verify-v175-kernel.py'),
    ('pack-v174.py', 'pack-v175.py'),
])
clone('temporary-boot-v174.sh', 'temporary-boot-v175.sh', [
    (str(previous), str(out)),
    ('boot-thor-unixnu-v174-cellular.img', 'boot-thor-unixnu-v175-switcher-recovery.img'),
    ('temporary-boot-v174.log', 'temporary-boot-v175.log'),
    ('booting v174', 'booting v175'),
])
clone('build-and-boot-v174.sh', 'build-and-boot-v175.sh', [
    ('temporary-boot-v174.log', 'temporary-boot-v175.log'),
    ('temporary-boot-v174.sh', 'temporary-boot-v175.sh'),
    ('run-v174.sh', 'run-v175.sh'),
    ('boot-thor-unixnu-v174-cellular.img', 'boot-thor-unixnu-v175-switcher-recovery.img'),
])
rewind = (previous / 'rewind-xnu.py').read_text()
anchor = "latest_dir = root / 'v172-patches'\n"
start = rewind.index(anchor)
stop = rewind.index("display_dir = root / 'v170-patches'", start)
write('rewind-xnu.py', rewind[:start] + """for latest_version in (174, 173, 172, 171):
    latest_dir = root / f'v{latest_version}-patches'
    manifest = latest_dir / 'xnu.json'
    if not manifest.exists() and latest_version >= 173:
        continue
    latest = json.loads(manifest.read_text())
    verify(work, latest['after'])
    verify(latest_dir, latest['patches'])
    for relative, checksum in latest['after'].items():
        stat = (work / relative).stat()
        times.setdefault(relative, [checksum, stat.st_atime_ns, stat.st_mtime_ns])
    for patch in reversed(tuple(latest['patches'])):
        command = ['git', '-C', str(work), 'apply', '--reverse']
        subprocess.run(command + ['--check', str(latest_dir / patch)], check=True)
        subprocess.run(command + [str(latest_dir / patch)], check=True)
    verify(work, latest['before'])

""" + rewind[stop:])

builder = 'device/scripts/build-xnu-ipados18.sh'
clone(builder, builder, [
    ('v174-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi\nBOOT_PROGRESS=',
     '''v174-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
if [ -s "$ROOT/../v175-patches/xnu.json" ]; then
  python3 "$ROOT/../v175-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])
verify = (previous / 'verify-v174-kernel.py').read_text()
verify = rename_revision(verify, {
    'v174 did not build with the proven v173': 'v175 did not build with the proven v174',
    'byte-identical v173 source': 'byte-identical v174 source',
    'Failed v174 linkage': 'Failed v175 linkage',
    'Verified v174 linkage': 'Verified v175 linkage',
    'reach the v174 build tree': 'reach the v175 build tree',
})
start = verify.index("inherited = json.loads((out / 'v171-patches/xnu.json')")
stop = verify.index('for relative, sha256 in expected.items():', start)
verify = verify[:start] + """expected = {display['file']: display['after_sha256']}
for version in (171, 172, 173, 174, 175):
    manifest = out / f'v{version}-patches/xnu.json'
    if manifest.is_file() or version <= 172:
        expected.update(json.loads(manifest.read_text())['after'])
latest_xnu = out / 'v175-patches/xnu.json'
extra_sources = json.loads(latest_xnu.read_text())['after'] if latest_xnu.is_file() else {}
""" + verify[stop:]
start = verify.index("device_manifest = patches / 'device.json'")
stop = verify.index('for relative, sha256 in device_sources.items():', start)
verify = verify[:start] + """device_sources = {}
for version in (173, 174, 175):
    manifest = out / f'v{version}-patches/device.json'
    if manifest.is_file() or version < 175:
        device_sources.update(json.loads(manifest.read_text()))
""" + verify[stop:]
write('verify-v175-kernel.py', verify)

(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v175.sh', 'temporary-boot-v175.sh', 'build-and-boot-v175.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print(f'v175 baseline configured, {len(checksums)} inherited device file digests verified.')
