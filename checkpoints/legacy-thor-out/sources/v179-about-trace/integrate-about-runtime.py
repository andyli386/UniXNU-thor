from pathlib import Path
import hashlib
import json
import shutil
import subprocess

out = Path.cwd()
stage = out.parent / 'v179-about-runtime'
helper = stage / 'runtime/libpong-about-v179.dylib'
expected = '9173974ada6b4e39dcaca88b7a07d4a578de14091f49b15db3fc81d061a431cd'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
if sha(helper) != expected:
    raise SystemExit('Unexpected standalone About runtime')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(helper)], check=True)
target = out / 'runtime/libpong-about-v179.dylib'
shutil.copy2(helper,target)
if sha(target) != expected:
    raise SystemExit('About runtime copy failed')
baseline = out.parent / 'v178-freeze-guard/runtime'
checks = {}
for name in ('libpong-ui.dylib','PongMetalBridge.dylib','libvulkan_freedreno.dylib','ui-tag.txt'):
    if (out/'runtime'/name).read_bytes() != (baseline/name).read_bytes():
        raise SystemExit(f'Unexpected existing runtime change at {name}')
    checks[name] = sha(out/'runtime'/name)
checks[target.name] = expected
source_dir = out / 'v179-patches/about-runtime'
source_dir.mkdir()
for name in ('about_trace18.c','build-about-trace.sh'):
    shutil.copy2(stage/name,source_dir/name)
checks['about_source_sha256'] = sha(source_dir/'about_trace18.c')
(out/'v179-patches/runtime.json').write_text(json.dumps(checks,indent=2)+'\n')
(out/'runtime/verified.ready').touch()
print('Verified standalone About payload and retained baseline runtime identities')
