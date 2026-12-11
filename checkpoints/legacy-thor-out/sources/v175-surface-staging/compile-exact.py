import json
from pathlib import Path
import subprocess

out = Path.cwd()
old = out.parent / 'v174-cellular'
db = old / 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOSurface.cpo.json'
record = json.JSONDecoder().raw_decode(db.read_text())[0]
args = record['arguments']
source = Path(record['file'])
args[args.index(str(source))] = str(out / 'patched.cpp')
args[args.index('-o') + 1] = str(out / 'patched.cpo')
args += ['-iquote', str(source.parent)]
for flag, name in [('-MF', 'patched.cpd'), ('-MJ', 'patched.cpo.json'), ('-MT', 'patched.cpo')]:
    if flag in args:
        args[args.index(flag) + 1] = str(out / name)
subprocess.run(args, cwd=record['directory'], check=True)
subprocess.run(['/usr/bin/file', str(out / 'patched.cpo')], check=True)
