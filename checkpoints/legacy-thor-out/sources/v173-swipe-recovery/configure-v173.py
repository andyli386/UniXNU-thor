from pathlib import Path
import hashlib
import json
import os
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v172-swipe-stability'
if not (out / 'baseline-copy.ready').is_file():
    raise SystemExit('Wait for the baseline copy.')
if (out / 'isolation.ready').exists():
    raise SystemExit('The v173 baseline is already configured.')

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
    'device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs', 'device/drivers/PongPower',
    'device/scripts/build-xnu-ipados18.sh', 'build-tree/.cache/xnu-work', 'build-tree/.cache/xnu-work/.git/objects',
    'build-tree/build', 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
):
    path = out / relative
    if path.resolve(strict=True) != path or path.samefile(previous / relative):
        raise SystemExit(f'Expected a separate v173 copy at {path}')
for confined in ('device', 'build-tree', 'runtime', 'v172-patches'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v172: {path}')
git_env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
git = subprocess.check_output(
    ['git', '-C', str(work), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    text=True, env=git_env,
).strip()
if Path(git).resolve(strict=True) != work / '.git' or (work / '.git/objects/info/alternates').exists():
    raise SystemExit('XNU git metadata or objects are shared.')

console = out / 'v172-patches/console'
for name, checksum in json.loads((console / 'SHA256.json').read_text()).items():
    path = console / name
    if path.resolve(strict=True) != path or path.samefile(previous / 'v172-patches/console' / name):
        raise SystemExit(f'Shared signed console payload at {path}')
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise SystemExit(f'Unexpected signed console payload at {path}')
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(console / 'libpong-console-v172.dylib')], check=True)
inherited_header = work / 'bsd/kern/thor_console_v172_payload.h'
if inherited_header.read_bytes() != (console / inherited_header.name).read_bytes():
    raise SystemExit('The compiled v172 console header does not match the retained payload.')

header = 'runtime/thor_metal_pool_payload.h'
runtime = (out / header).read_text()
if runtime.count(str(previous) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two inherited runtime payload paths.')
rewrite(header, runtime, [(str(previous) + '/runtime/', str(out) + '/runtime/')])

(out / 'v173-patches').mkdir(exist_ok=True)
clone('v172-patches/apply-xnu.py', 'v173-patches/apply-xnu.py', [
    ('v172 overlay', 'v173 overlay'),
    ('v172 XNU overlay', 'v173 XNU overlay'),
    ('identical to v171', 'identical to v172'),
    ('against v171', 'against v172'),
    ('v171-freeze-diagnostics', previous.name),
])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v172.py', 'rebase-derived-v173.py', [
    ("'v171-freeze-diagnostics'", repr(previous.name)),
    ('retains a v171 path', 'retains a v172 path'),
])
clone('pack-v172.py', 'pack-v173.py', [
    ('boot-thor-unixnu-v172-swipe-stability.img', 'boot-thor-unixnu-v173-swipe-recovery.img'),
    ('boot-thor-unixnu-v171-freeze-diagnostics.img', 'boot-thor-unixnu-v172-swipe-stability.img'),
    ('v171-freeze-diagnostics', previous.name),
    ('title = "Thor v172 Swipe Stability"', 'title = "Thor v173 Swipe Recovery"'),
    ('title = "Thor v171 Freeze Diagnostics"', 'title = "Thor v172 Swipe Stability"'),
    ('pack-v172.', 'pack-v173.'),
    ('kernel matches v171.', 'kernel matches v172.'),
    ('Readback verified for Thor v172', 'Readback verified for Thor v173'),
])
clone('run-v172.sh', 'run-v173.sh', [
    ('v171-freeze-diagnostics', previous.name),
    ('v172.py', 'v173.py'),
    ('verify-v172-kernel.py', 'verify-v173-kernel.py'),
])
clone('temporary-boot-v172.sh', 'temporary-boot-v173.sh', [
    (previous.name, out.name), ('v172', 'v173'),
])
clone('build-and-boot-v172.sh', 'build-and-boot-v173.sh', [
    (previous.name, out.name), ('temporary-boot-v172', 'temporary-boot-v173'), ('run-v172.sh', 'run-v173.sh'),
])

rewind = (previous / 'rewind-xnu.py').read_text()
start = "latest_dir = root / 'v171-patches'"
end = "display_dir = root / 'v170-patches'"
begin_at = rewind.index(start)
end_at = rewind.index(end, begin_at)
reverse_stage = rewind[begin_at:end_at]
reverse_stage = reverse_stage.replace("    times[relative] = [checksum, stat.st_atime_ns, stat.st_mtime_ns]",
                                      "    times.setdefault(relative, [checksum, stat.st_atime_ns, stat.st_mtime_ns])")
write('rewind-xnu.py',
      rewind[:begin_at] + reverse_stage.replace('v171-patches', 'v172-patches') + reverse_stage + rewind[end_at:])

builder = 'device/scripts/build-xnu-ipados18.sh'
rewrite(builder, (out / builder).read_text(), [
    ('thor_console_v172_payload.h"\nfi\nBOOT_PROGRESS=',
     '''thor_console_v172_payload.h"
fi
if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
if [ -s "$ROOT/../v173-patches/xnu.json" ]; then
  python3 "$ROOT/../v173-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])
clone('verify-v172-kernel.py', 'verify-v173-kernel.py', [
    ('v172 did not build with the proven v171', 'v173 did not build with the proven v172'),
    ('byte-identical v171 source', 'byte-identical v172 source'),
    ('v172 linkage', 'v173 linkage'),
    ("patches = out / 'v172-patches'",
     "prior = json.loads((out / 'v172-patches/xnu.json').read_text())['after']\npatches = out / 'v173-patches'"),
    ("**inherited, **extra_sources", "**inherited, **prior, **extra_sources"),
    ("markers.append((console / 'libpong-console-v172.dylib').read_bytes())",
     """if digest(work / 'bsd/kern/thor_console_v172_payload.h') != digest(console / 'thor_console_v172_payload.h'):
    raise SystemExit('Verified v172 console payload header did not reach the v173 build tree.')
markers.append((console / 'libpong-console-v172.dylib').read_bytes())"""),
])

(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v173.sh', 'temporary-boot-v173.sh', 'build-and-boot-v173.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print('v173 baseline configured.')
