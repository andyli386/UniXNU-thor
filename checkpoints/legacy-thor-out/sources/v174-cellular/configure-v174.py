from pathlib import Path
import hashlib
import json
import os
import subprocess

out = Path(__file__).resolve().parent
previous = out.parent / 'v173-swipe-recovery'
if not (out / 'baseline-copy.ready').is_file():
    raise SystemExit('Wait for the baseline copy.')
if (out / 'isolation.ready').exists():
    raise SystemExit('The v174 baseline is already configured.')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rewrite(relative, source, edits):
    for old, new in edits:
        if old not in source:
            raise SystemExit(f'Missing anchor {old!r} for {relative}')
        source = source.replace(old, new)
    path = out / relative
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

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
        raise SystemExit(f'Expected a separate v174 copy at {path}')
for confined in ('device', 'build-tree', 'runtime', 'v172-patches', 'v173-patches'):
    for folder, subdirs, files in os.walk(out / confined):
        for name in subdirs + files:
            path = Path(folder) / name
            if path.is_symlink() and path.resolve().is_relative_to(previous):
                raise SystemExit(f'Retained link onto v173: {path}')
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
    if digest(path) != checksum:
        raise SystemExit(f'Unexpected signed console payload at {path}')
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(console / 'libpong-console-v172.dylib')], check=True)
inherited_header = work / 'bsd/kern/thor_console_v172_payload.h'
if inherited_header.read_bytes() != (console / inherited_header.name).read_bytes():
    raise SystemExit('The compiled v172 console header does not match the retained payload.')

for relative, checksum in json.loads((out / 'v173-patches/device.json').read_text()).items():
    path = out / 'device' / relative
    if path.resolve(strict=True) != path or path.samefile(previous / 'device' / relative) or digest(path) != checksum:
        raise SystemExit(f'Unexpected inherited v173 device source {path}')

header = 'runtime/thor_metal_pool_payload.h'
runtime = (out / header).read_text()
if runtime.count(str(previous) + '/runtime/') + runtime.count(str(out) + '/runtime/') != 2:
    raise SystemExit('Expected exactly two baseline runtime payload paths.')
path = out / header
path.write_text(runtime.replace(str(previous) + '/runtime/', str(out) + '/runtime/'))

(out / 'v174-patches').mkdir(exist_ok=True)
source = (previous / 'v173-patches/apply-xnu.py').read_text()
for old, new in (
    ('v173 overlay', 'v174 overlay'),
    ('v173 XNU overlay', 'v174 XNU overlay'),
    ('identical to v172', 'identical to v173'),
    ('against v172', 'against v173'),
    ('v172-swipe-stability', previous.name),
):
    if old not in source:
        raise SystemExit(f'Missing anchor {old!r} for overlay helper')
    source = source.replace(old, new)
rewrite('v174-patches/apply-xnu.py', source, [])
clone('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
clone('rebase-derived-v173.py', 'rebase-derived-v174.py', [
    ("'v172-swipe-stability'", repr(previous.name)),
    ('retains a v172 path', 'retains a v173 path'),
])
clone('pack-v173.py', 'pack-v174.py', [
    ('boot-thor-unixnu-v173-swipe-recovery.img', 'boot-thor-unixnu-v174-cellular.img'),
    ('boot-thor-unixnu-v172-swipe-stability.img', 'boot-thor-unixnu-v173-swipe-recovery.img'),
    ('v172-swipe-stability', previous.name),
    ('title = "Thor v173 Swipe Recovery"', 'title = "Thor v174 Cellular"'),
    ('title = "Thor v172 Swipe Stability"', 'title = "Thor v173 Swipe Recovery"'),
    ('pack-v173.', 'pack-v174.'),
    ('kernel matches v172.', 'kernel matches v173.'),
    ('Readback verified for Thor v173', 'Readback verified for Thor v174'),
    ('from pathlib import Path\n', 'from pathlib import Path\nimport json\nimport re\nimport tomllib\n'),
    ('with tempfile.TemporaryDirectory(', '''replacement_args = out / 'v174-patches/boot-args.txt'
manifest = None
if replacement_args.is_file():
    original_args, = (entry['args'] for entry in tomllib.loads(config.decode())['entry'] if entry.get('type') == 'xnu')
    new_args = replacement_args.read_text().removesuffix('\\n')
    if not 0 < len(new_args) <= 1023 or any(not 0x20 <= ord(char) <= 0x7e for char in new_args):
        raise SystemExit('Expected 1–1023 printable ASCII bytes of Thor boot arguments.')
    matches = list(re.finditer(rb'(?m)^[ \\t]*args[ \\t]*=[ \\t]*("[^"\\n]*")[ \\t]*$', config))
    matches = [match for match in matches if tomllib.loads('v=' + match[1].decode())['v'] == original_args]
    if len(matches) != 1:
        raise SystemExit('Could not uniquely identify the template XNU argument line.')
    start, end = matches[0].span(1)
    config = config[:start] + json.dumps(new_args).encode('ascii') + config[end:]
    readback, = (entry for entry in tomllib.loads(config.decode())['entry'] if entry.get('type') == 'xnu')
    if readback['args'] != new_args:
        raise SystemExit('Rewritten XNU argument line failed TOML readback.')
    manifest_data = json.loads(helpers['fat_read'](original, helpers['MANIFEST']))
    manifest_data['boot_args'] = new_args
    manifest = (json.dumps(manifest_data, indent=2, ensure_ascii=False) + '\\n').encode('utf-8')
    command_size = len(new_args)
with tempfile.TemporaryDirectory('''),
    ("    for local, location in ((native, helpers['KERNEL']), (menu, helpers['TOML'])):",
     """    replacements = [(native, helpers['KERNEL']), (menu, helpers['TOML'])]
    if manifest is not None:
        manifest_file = stage / 'pong-boot-manifest.json'
        manifest_file.write_bytes(manifest)
        replacements.append((manifest_file, helpers['MANIFEST']))
    for local, location in replacements:"""),
    ("members - {helpers['KERNEL'], helpers['TOML']}", "members - {location for _, location in replacements}"),
    ("    with image.open('r+b') as stream:", """    if manifest is not None and helpers['fat_read'](volume, helpers['MANIFEST']) != manifest:
        raise SystemExit('The candidate boot manifest failed FAT readback.')
    with image.open('r+b') as stream:"""),
])
clone('run-v173.sh', 'run-v174.sh', [
    ('v172-swipe-stability', previous.name),
    ('rebase-derived-v173.py', 'rebase-derived-v174.py'),
    ('verify-v173-kernel.py', 'verify-v174-kernel.py'),
    ('pack-v173.py', 'pack-v174.py'),
])
clone('temporary-boot-v173.sh', 'temporary-boot-v174.sh', [
    (str(previous), str(out)),
    ('boot-thor-unixnu-v173-swipe-recovery.img', 'boot-thor-unixnu-v174-cellular.img'),
    ('temporary-boot-v173.log', 'temporary-boot-v174.log'),
    ('booting v173', 'booting v174'),
])
clone('build-and-boot-v173.sh', 'build-and-boot-v174.sh', [
    ('temporary-boot-v173.log', 'temporary-boot-v174.log'),
    ('temporary-boot-v173.sh', 'temporary-boot-v174.sh'),
    ('run-v173.sh', 'run-v174.sh'),
    ('boot-thor-unixnu-v173-swipe-recovery.img', 'boot-thor-unixnu-v174-cellular.img'),
])
clone('rewind-xnu.py', 'rewind-xnu.py', [])

builder = 'device/scripts/build-xnu-ipados18.sh'
rewrite(builder, (previous / builder).read_text(), [
    ('v173-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi\nBOOT_PROGRESS=',
     '''v173-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
if [ -s "$ROOT/../v174-patches/xnu.json" ]; then
  python3 "$ROOT/../v174-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS='''),
])
clone('verify-v173-kernel.py', 'verify-v174-kernel.py', [
    ('v173 did not build with the proven v172', 'v174 did not build with the proven v173'),
    ('byte-identical v172 source', 'byte-identical v173 source'),
    ('Failed v173 linkage', 'Failed v174 linkage'),
    ('Verified v173 linkage', 'Verified v174 linkage'),
    ('reach the v173 build tree', 'reach the v174 build tree'),
    ("patches = out / 'v173-patches'\nextra = patches / 'xnu.json'",
     """last = out / 'v173-patches'
last_xnu = last / 'xnu.json'
last_sources = json.loads(last_xnu.read_text())['after'] if last_xnu.is_file() else {}
patches = out / 'v174-patches'
extra = patches / 'xnu.json'"""),
    ("**inherited, **prior, **extra_sources", "**inherited, **prior, **last_sources, **extra_sources"),
    ("device_sources = json.loads(device_manifest.read_text()) if device_manifest.is_file() else {}",
     """device_sources = json.loads((last / 'device.json').read_text())
if device_manifest.is_file():
    device_sources.update(json.loads(device_manifest.read_text()))"""),
])

(out / 'build-kernel.sh').chmod(0o755)
for script in ('build-kernel.sh', 'run-v174.sh', 'temporary-boot-v174.sh', 'build-and-boot-v174.sh', builder):
    subprocess.run(['/bin/bash', '-n', str(out / script)], check=True)
print('v174 baseline configured.')
