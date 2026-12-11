from pathlib import Path
import hashlib
import json
import os
import re
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v175-switcher-recovery'
work = out / 'build-tree/.cache/xnu-work'
if not (out / 'baseline-copy.ready').is_file() or (out / 'isolation.ready').exists():
    raise SystemExit('Expected a completed, unconfigured baseline clone.')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def isolated(relative):
    path = out / relative
    if path.resolve(strict=True) != path or path.samefile(previous / relative):
        raise SystemExit(f'Expected a separate v176 copy at {path}')
    return path

def write(relative, source):
    path = out / relative
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

def clone(old, new, edits):
    source = (previous / old).read_text()
    anchors = dict(edits)
    for anchor in anchors:
        if anchor not in source:
            raise SystemExit(f'Missing anchor {anchor!r} for {new}')
    if anchors:
        pattern = '|'.join(re.escape(term) for term in sorted(anchors, key=len, reverse=True))
        source = re.sub(pattern, lambda match: anchors[match[0]], source)
    write(new, source)

for relative in (
    'device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs', 'device/drivers/PongPower',
    'device/scripts/build-xnu-ipados18.sh', 'build-tree/.cache/xnu-work', 'build-tree/.cache/xnu-work/.git/objects',
    'build-tree/build', 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
):
    isolated(relative)
for confined in ('device', 'build-tree', 'runtime', 'v172-patches', 'v173-patches', 'v174-patches', 'v175-patches'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v175: {path}')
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
for layer in ('v173-patches', 'v174-patches', 'v175-patches'):
    checksums.update(json.loads(isolated(layer + '/device.json').read_text()))
for relative, checksum in checksums.items():
    path = isolated('device/' + relative)
    if digest(path) != checksum or digest(previous / 'device' / relative) != checksum:
        raise SystemExit(f'Unexpected inherited v175 device source {path}')

path = isolated('runtime/thor_metal_pool_payload.h')
runtime = path.read_text()
if runtime.count(str(previous) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two baseline runtime payload paths.')
path.write_text(runtime.replace(str(previous) + '/runtime/', str(out) + '/runtime/'))

(out / 'v176-patches').mkdir(exist_ok=True)
clone('v175-patches/apply-xnu.py', 'v176-patches/apply-xnu.py', [
    ('v175 overlay', 'v176 overlay'),
    ('v175 XNU overlay', 'v176 XNU overlay'),
    ('identical to v174', 'identical to v175'),
    ('against v174', 'against v175'),
    ('v174-cellular', previous.name),
])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v175.py', 'rebase-derived-v176.py', [
    ("'v174-cellular'", repr(previous.name)),
    ('retains a v174 path', 'retains a v175 path'),
])
clone('pack-v175.py', 'pack-v176.py', [
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
    ('boot-thor-unixnu-v174-cellular.img', 'boot-thor-unixnu-v175-switcher-recovery.img'),
    ('v174-cellular', previous.name),
    ('title = "Thor v175 Switcher Recovery"', 'title = "Thor v176 Switcher Guard"'),
    ('title = "Thor v174 Cellular"', 'title = "Thor v175 Switcher Recovery"'),
    ('pack-v175.', 'pack-v176.'),
    ('kernel matches v174.', 'kernel matches v175.'),
    ('Readback verified for Thor v175', 'Readback verified for Thor v176'),
    ('v175-patches/boot-args.txt', 'v176-patches/boot-args.txt'),
])
clone('run-v175.sh', 'run-v176.sh', [
    ('v174-cellular', previous.name),
    ('rebase-derived-v175.py', 'rebase-derived-v176.py'),
    ('verify-v175-kernel.py', 'verify-v176-kernel.py'),
    ('pack-v175.py', 'pack-v176.py'),
])
clone('temporary-boot-v175.sh', 'temporary-boot-v176.sh', [
    (str(previous), str(out)),
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
    ('temporary-boot-v175.log', 'temporary-boot-v176.log'),
    ('booting v175', 'booting v176'),
])
clone('build-and-boot-v175.sh', 'build-and-boot-v176.sh', [
    ('temporary-boot-v175.log', 'temporary-boot-v176.log'),
    ('temporary-boot-v175.sh', 'temporary-boot-v176.sh'),
    ('run-v175.sh', 'run-v176.sh'),
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
])
clone('rewind-xnu.py', 'rewind-xnu.py', [('(174, 173, 172, 171)', '(175, 174, 173, 172, 171)')])

builder = 'device/scripts/build-xnu-ipados18.sh'
clone(builder, builder, [
    ('v175-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi\nBOOT_PROGRESS=',
     '''v175-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
if [ -s "$ROOT/../v176-patches/xnu.json" ]; then
  python3 "$ROOT/../v176-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])
clone('verify-v175-kernel.py', 'verify-v176-kernel.py', [
    ('v175 did not build with the proven v174', 'v176 did not build with the proven v175'),
    ('byte-identical v174 source', 'byte-identical v175 source'),
    ('Failed v175 linkage', 'Failed v176 linkage'),
    ('Verified v175 linkage', 'Verified v176 linkage'),
    ('reach the v175 build tree', 'reach the v176 build tree'),
    ('(171, 172, 173, 174, 175)', '(171, 172, 173, 174, 175, 176)'),
    ("latest_xnu = out / 'v175-patches/xnu.json'", "latest_xnu = out / 'v176-patches/xnu.json'"),
    ('(173, 174, 175)', '(173, 174, 175, 176)'),
    ('or version < 175:', 'or version < 176:'),
])
clone('check-replay-v175.py', 'check-replay-v176.py', [
    ('v174-cellular', previous.name),
    ('(173, 174)', '(173, 174, 175)'),
    ('v175-stock-replay.', 'v176-stock-replay.'),
    ('v175-overlay-helper.', 'v176-overlay-helper.'),
    ('v175-patches/apply-xnu.py', 'v176-patches/apply-xnu.py'),
    ('v175 stock rewind', 'v176 stock rewind'),
])
clone('check-pack-v175.sh', 'check-pack-v176.sh', [
    ('pack-replay-v175.', 'pack-replay-v176.'),
    ('v174-cellular', previous.name),
    ('"$stage/v175"', '"$stage/v176"'),
    ('v175-patches', 'v176-patches'),
    ('pack-v175.py', 'pack-v176.py'),
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
    ('boot-thor-unixnu-v174-cellular.img', 'boot-thor-unixnu-v175-switcher-recovery.img'),
    ('v173-swipe-recovery/kernel', 'v174-cellular/kernel'),
])
(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v176.sh', 'temporary-boot-v176.sh', 'build-and-boot-v176.sh',
               'check-pack-v176.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print(f'v176 baseline configured, {len(checksums)} inherited device file digests verified.')
