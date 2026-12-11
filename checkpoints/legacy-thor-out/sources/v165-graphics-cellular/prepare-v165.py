import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parent
previous = out.parent / 'v164-frame-modem'
v163 = out.parent / 'v163-fence-pas'

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f'Unexpected source anchor {old!r}')
    return text.replace(old, new, 1)

def write(name, text):
    if name.endswith('.py'):
        compile(text, name, 'exec')
    (out / name).write_text(text)

def read(name):
    return (previous / name).read_text()

scopes = {'xnu': 'build-tree/.cache/xnu-work', 'adreno': 'device/drivers/PongAdreno',
          'power': 'device/drivers/PongPower', 'ufs': 'device/drivers/NativeUfs'}
for folder in ('device', 'build-tree/build', *scopes.values()):
    path = out / folder
    if path.resolve(strict=True) != path:
        raise SystemExit(f'Source path is not isolated: {path}')

header = out / 'runtime/thor_metal_pool_payload.h'
text = header.read_text().replace(str(previous) + '/runtime/', str(out) + '/runtime/')
assert text.count(str(out) + '/runtime/') == 2
header.write_text(text)

patchdir = out / 'v164-patches'
manifest = json.loads((patchdir / 'sources.json').read_text())
adreno = out / scopes['adreno']
graphics = manifest['adreno']
with tempfile.TemporaryDirectory(dir=out) as directory:
    temporary = Path(directory)
    for name, digest in graphics['after'].items():
        staged = temporary / name
        assert hashlib.sha256((adreno / name).read_bytes()).hexdigest() == digest
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adreno / name, staged)
    for patch in reversed(tuple(graphics['patches'])):
        path = patchdir / patch
        assert hashlib.sha256(path.read_bytes()).hexdigest() == graphics['patches'][patch]
        args = ['git', '-C', str(temporary), 'apply', '--reverse']
        subprocess.run([*args, '--check', str(path)], check=True)
        subprocess.run([*args, str(path)], check=True)
    for name, digest in graphics['before'].items():
        assert hashlib.sha256((temporary / name).read_bytes()).hexdigest() == digest
    for name in graphics['before']:
        (temporary / name).replace(adreno / name)
for scope, reference, version in (('adreno', v163, 'before'),
                                   ('power', previous, 'after'),
                                   ('ufs', previous, 'after')):
    for name in manifest[scope][version]:
        folder = scopes[scope]
        if (out / folder / name).read_bytes() != (reference / folder / name).read_bytes():
            raise SystemExit(f'Unexpected v165 {scope} source: {name}')
    print(f'{scope} sources match {reference.name}', flush=True)

build_hook = out / 'device/scripts/build-xnu-ipados18.sh'
hook = 'if [ -s "$ROOT/../v164-patches/sources.json" ]; then\n  python3 "$ROOT/../thor-v164-stage-patches.py" xnu\nfi\n'
build_hook.write_text(replace_once(build_hook.read_text(), hook,
                                   '# v165 uses the v163 display locking and reader release.\n'))
write('rewind-xnu.py', replace_once(read('rewind-xnu.py'), "steps = [('v163-patches','xnu')",
                                   "steps = [('v164-patches','xnu'), ('v163-patches','xnu')"))
rebase = read('rebase-derived-v164.py').replace("'v163-fence-pas'", repr(previous.name))
write('rebase-derived-v165.py', rebase.replace('retains a v163 path', 'retains a v164 path'))
write('build-kernel.sh', replace_once(read('build-kernel.sh'), previous.name, out.name))
markers = [line for line in read('kernel-markers.txt').splitlines()
           if line and not line.startswith(('PONG GPU IRQ RETIRE V164:', 'PONG GPU WAIT V164:', 'PONG DISPLAY V164:'))]
for prefix in ('THOR PAS V164: phase=support-control pas=13',
               'THOR PAS V164: phase=method-availability svc=2 cmd=',
               'THOR MODEM FW V164: slot='):
    if prefix not in markers:
        raise SystemExit(f'Missing cellular marker: {prefix}')
write('kernel-markers.txt', '\n'.join(markers) + '\n')

verify = read('verify-v164-kernel.py').replace('v164 did not build with the proven v163', 'v165 did not build with the proven v164')
verify = verify.replace('Verified byte-identical v163 source', 'Verified byte-identical v164 source')
verify = verify.replace('linked v164 component markers', 'linked cellular component markers')
verify = verify.replace('v164 linkage', 'v165 linkage')
check = """
root = out.parent / 'v163-fence-pas'
manifest = json.loads((out / 'v164-patches/sources.json').read_text())
for folder, names in (('build-tree/.cache/xnu-work', manifest['xnu']['before']),
                      ('device/drivers/PongAdreno', manifest['adreno']['before'])):
    for relative in names:
        if digest(out / folder / relative) != digest(root / folder / relative):
            raise SystemExit(f'Graphics rollback differs from v163: {relative}')
print('v165 source rollback matches the v163 compositor and Adreno sources.', flush=True)
"""
verify = replace_once(verify, '\nlinked = subprocess.check_output(', '\n' + check + '\nlinked = subprocess.check_output(')
anchor = "    print(f'Verified v165 linkage"
verify = replace_once(verify, anchor,
'''        for removed in (b'PONG GPU IRQ RETIRE V164:', b'PONG GPU WAIT V164:', b'PONG DISPLAY V164:'):
            if image.find(removed) != -1:
                raise SystemExit(f'Linked a rolled-back graphics path: {name} {removed!r}')
''' + anchor)
write('verify-v165-kernel.py', verify)
boot = read('temporary-boot-v164.sh').replace(previous.name, out.name).replace('v164', 'v165')
write('temporary-boot-v165.sh', boot)
