from pathlib import Path
import hashlib
import json
import subprocess

project = Path('/__THOR_ARCHIVE__/THOR_LEGACY')
staged = project / 'thor-out/v159-metal-staging'
baseline = project / 'thor-out/v158-metal-staging'
candidate = staged / 'experimental-runtime/PongMetalBridge.dylib'
expected = baseline / 'runtime/PongMetalBridge.dylib'
obj = staged / 'bridge/PongMetalFrontend.o'
archive = staged / 'target/aarch64-apple-ios/release/libpong_metal_bridge.a'
recipe = json.loads((baseline / 'bridge/build-command.json').read_text())
candidate.parent.mkdir(exist_ok=True)
assert archive.stat().st_size and obj.stat().st_size
args = recipe['link']
for i,arg in enumerate(args):
    if arg.endswith('PongMetalFrontend.o'):
        args[i] = str(obj)
    elif arg.startswith('-Wl,-force_load,'):
        args[i] = '-Wl,-force_load,' + str(archive)
    elif arg == str(expected):
        args[i] = str(candidate)
(staged / 'experimental-link-command.json').write_text(json.dumps(args, indent=2) + '\n')
subprocess.run(args, check=True)
subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--pagesize', '4096', candidate], check=True)
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', candidate], check=True)

def read_lines(tool, *options, product):
    return subprocess.check_output(['xcrun', tool, *options, product], text=True).splitlines()

identity = read_lines('dwarfdump', '--uuid', product=candidate)
shares = {path: set(read_lines('nm', '-gjU', product=path)) for path in (candidate, expected)}
imports = {path: read_lines('otool','-L',product=path)[1:] for path in (candidate, expected)}
archs = read_lines('lipo', '-archs', product=candidate)
report = dict(candidate=str(candidate), same_install_name=read_lines(
     'otool','-D',product=candidate)[1:]==read_lines('otool','-D',product=expected)[1:],
              uuid=identity[0], archs=archs, same_imports=imports[candidate]==imports[expected],
              candidate_only_exports=sorted(shares[candidate]-shares[expected]),
              baseline_only_exports=sorted(shares[expected]-shares[candidate]),
              exact_v158_runtime_provenance=False, deployable=False,
              sha256=hashlib.sha256(candidate.read_bytes()).hexdigest())
(staged / 'experimental-relink-result.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
