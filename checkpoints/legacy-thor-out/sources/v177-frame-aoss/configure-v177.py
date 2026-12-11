from pathlib import Path
import hashlib
import json
import os
import re
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v176-switcher-guard'
work = out / 'build-tree/.cache/xnu-work'
if not (out / 'baseline-copy.ready').is_file() or (out / 'isolation.ready').exists():
    raise SystemExit('Expected an unconfigured baseline clone.')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def isolated(relative):
    path = out / relative
    if path.resolve(strict=True) != path or path.samefile(previous / relative):
        raise SystemExit(f'Expected a separate v177 copy at {path}')
    return path

def clone(old, new, edits):
    source = (previous / old).read_text()
    anchors = dict(edits)
    for anchor in anchors:
        if anchor not in source:
            raise SystemExit(f'Missing anchor {anchor!r} for {new}')
    if anchors:
        pattern = '|'.join(re.escape(term) for term in sorted(anchors, key=len, reverse=True))
        source = re.sub(pattern, lambda match: anchors[match[0]], source)
    path = out / new
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

for relative in (
    'device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs', 'device/drivers/PongPower',
    'device/scripts/build-xnu-ipados18.sh', 'build-tree/.cache/xnu-work', 'build-tree/.cache/xnu-work/.git/objects',
    'build-tree/build', 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
):
    isolated(relative)
for confined in ('device', 'build-tree', 'runtime', 'v172-patches', 'v173-patches', 'v174-patches', 'v175-patches', 'v176-patches'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v176: {path}')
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
for version in (173, 174, 175, 176):
    checksums.update(json.loads(isolated(f'v{version}-patches/device.json').read_text()))
for relative, checksum in checksums.items():
    path = isolated('device/' + relative)
    if digest(path) != checksum or digest(previous / 'device' / relative) != checksum:
        raise SystemExit(f'Unexpected inherited v176 device source {path}')

path = isolated('runtime/thor_metal_pool_payload.h')
runtime = path.read_text()
if runtime.count(str(previous) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two baseline runtime payload paths.')
path.write_text(runtime.replace(str(previous) + '/runtime/', str(out) + '/runtime/'))

(out / 'v177-patches').mkdir(exist_ok=True)
clone('v176-patches/apply-xnu.py', 'v177-patches/apply-xnu.py', [
    ('v176 overlay', 'v177 overlay'),
    ('v176 XNU overlay', 'v177 XNU overlay'),
    ('identical to v175', 'identical to v176'),
    ('against v175', 'against v176'),
    ('v175-switcher-recovery', previous.name),
])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v176.py', 'rebase-derived-v177.py', [
    ("'v175-switcher-recovery'", repr(previous.name)),
    ('retains a v175 path', 'retains a v176 path'),
])
clone('pack-v176.py', 'pack-v177.py', [
    ('boot-thor-unixnu-v176-switcher-guard.img', 'boot-thor-unixnu-v177-frame-aoss.img'),
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
    ('v175-switcher-recovery', previous.name),
    ('title = "Thor v176 Switcher Guard"', 'title = "Thor v177 Frame AOSS"'),
    ('title = "Thor v175 Switcher Recovery"', 'title = "Thor v176 Switcher Guard"'),
    ('pack-v176.', 'pack-v177.'),
    ('kernel matches v175.', 'kernel matches v176.'),
    ('Readback verified for Thor v176', 'Readback verified for Thor v177'),
    ('v176-patches/boot-args.txt', 'v177-patches/boot-args.txt'),
])
clone('run-v176.sh', 'run-v177.sh', [
    ('v175-switcher-recovery', previous.name),
    ('rebase-derived-v176.py', 'rebase-derived-v177.py'),
    ('verify-v176-kernel.py', 'verify-v177-kernel.py'),
    ('pack-v176.py', 'pack-v177.py'),
])
clone('temporary-boot-v176.sh', 'temporary-boot-v177.sh', [
    (str(previous), str(out)),
    ('boot-thor-unixnu-v176-switcher-guard.img', 'boot-thor-unixnu-v177-frame-aoss.img'),
    ('temporary-boot-v176.log', 'temporary-boot-v177.log'),
    ('booting v176', 'booting v177'),
])
clone('build-and-boot-v176.sh', 'build-and-boot-v177.sh', [
    ('temporary-boot-v176.log', 'temporary-boot-v177.log'),
    ('temporary-boot-v176.sh', 'temporary-boot-v177.sh'),
    ('run-v176.sh', 'run-v177.sh'),
    ('boot-thor-unixnu-v176-switcher-guard.img', 'boot-thor-unixnu-v177-frame-aoss.img'),
])
clone('rewind-xnu.py', 'rewind-xnu.py', [('(175, 174, 173, 172, 171)', '(176, 175, 174, 173, 172, 171)')])

builder = 'device/scripts/build-xnu-ipados18.sh'
clone(builder, builder, [
    ('v176-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi\nBOOT_PROGRESS=',
     '''v176-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
if [ -s "$ROOT/../v177-patches/xnu.json" ]; then
  python3 "$ROOT/../v177-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])
clone('verify-v176-kernel.py', 'verify-v177-kernel.py', [
    ('v176 did not build with the proven v175', 'v177 did not build with the proven v176'),
    ('byte-identical v175 source', 'byte-identical v176 source'),
    ('Failed v176 linkage', 'Failed v177 linkage'),
    ('Verified v176 linkage', 'Verified v177 linkage'),
    ('reach the v176 build tree', 'reach the v177 build tree'),
    ('(171, 172, 173, 174, 175, 176)', '(171, 172, 173, 174, 175, 176, 177)'),
    ("latest_xnu = out / 'v176-patches/xnu.json'", "latest_xnu = out / 'v177-patches/xnu.json'"),
    ('(173, 174, 175, 176)', '(173, 174, 175, 176, 177)'),
    ('or version < 176:', 'or version < 177:'),
])
clone('check-replay-v176.py', 'check-replay-v177.py', [
    ('v175-switcher-recovery', previous.name),
    ('(173, 174, 175)', '(173, 174, 175, 176)'),
    ('v176-stock-replay.', 'v177-stock-replay.'),
    ('v176-overlay-helper.', 'v177-overlay-helper.'),
    ('v176-patches/apply-xnu.py', 'v177-patches/apply-xnu.py'),
    ('v176 stock rewind', 'v177 stock rewind'),
])
clone('check-pack-v176.sh', 'check-pack-v177.sh', [
    ('pack-replay-v176.', 'pack-replay-v177.'),
    ('v175-switcher-recovery', previous.name),
    ('"$stage/v176"', '"$stage/v177"'),
    ('v176-patches', 'v177-patches'),
    ('pack-v176.py', 'pack-v177.py'),
    ('boot-thor-unixnu-v176-switcher-guard.img', 'boot-thor-unixnu-v177-frame-aoss.img'),
    ('boot-thor-unixnu-v175-switcher-recovery.img', 'boot-thor-unixnu-v176-switcher-guard.img'),
    ('v174-cellular/kernel', 'v175-switcher-recovery/kernel'),
])
(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v177.sh', 'temporary-boot-v177.sh', 'build-and-boot-v177.sh',
               'check-pack-v177.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print(f'v177 baseline configured, {len(checksums)} inherited device file digests verified.')
