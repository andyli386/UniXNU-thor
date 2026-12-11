from pathlib import Path
import hashlib
import json
import os
import struct
import subprocess

out = Path(__file__).resolve().parent
base = out.parents[1]
userland = base / 'UniXNU-pong/userland'
recipe = json.loads((out.parent / 'v158-metal-staging/ui/compile-switcher-runtime.json').read_text())
reference = out.parent / 'v170-session-progress/runtime/libpong-ui.dylib'
env = dict(os.environ, PATH='/opt/homebrew/bin:' + os.environ['PATH'])
tool_prefix = recipe[:9]

def sections(path):
    data = path.read_bytes()
    _, _, _, _, ncmds, _, _, _ = struct.unpack_from('<8I', data)
    offset = 32
    result = {}
    for _ in range(ncmds):
        command, cmdsize = struct.unpack_from('<2I', data, offset)
        if command == 0x19:
            nsects = struct.unpack_from('<I', data, offset + 64)[0]
            for ix in range(nsects):
                position = offset + 72 + 80 * ix
                sect, seg, _, size, file_offset = struct.unpack_from('<16s16sQQI', data, position)
                key = (seg.rstrip(b'\x00').decode(), sect.rstrip(b'\x00').decode())
                result[key] = data[file_offset:file_offset + size] if file_offset else None
        offset += cmdsize
    return result

variants = {
    'tree': userland / 'touch.c',
}
for commit in ('36a8801', 'f62243e', '2b59be7', 'a6a8a7f'):
    touch = out / f'{commit}-touch.c'
    touch.write_bytes(subprocess.check_output(['git', '-C', str(userland.parent), 'show', f'{commit}:userland/touch.c']))
    variants[commit] = touch

expected = sections(reference)
expected_full_hash = hashlib.sha256(reference.read_bytes()).hexdigest()
print(f'reference={expected_full_hash}', flush=True)
for arc in (True, False):
    metal = out / ('metal-arc.o' if arc else 'metal-mrr.o')
    args = tool_prefix + ['-fblocks', '-Wall', '-Wextra']
    if arc:
        args += ['-fobjc-arc']
    args += ['-c', str(userland / 'metal_smoke18.mm'), '-o', str(metal)]
    if subprocess.run(args, env=env).returncode:
        continue
    for version, touch in variants.items():
        stage = out / f"{version}-{'arc' if arc else 'mrr'}"
        stage.mkdir(exist_ok=True)
        candidate = stage / 'libpong-ui.dylib'
        args = [str(touch) if value.endswith('/v119-display-route/runtime/touch.c')
                else str(userland / 'settings_watch_stack18.c') if value.endswith('/v134-native-cadence/runtime/settings_watch_stack18.c')
                else str(metal) if value.endswith('/metal-smoke18.o')
                else value for value in recipe]
        args[-1] = str(candidate)
        print(f'checking {stage.name}', flush=True)
        if subprocess.run(args, env=env).returncode:
            continue
        subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--pagesize', '4096', str(candidate)], check=True)
        rebuilt = sections(candidate)
        expected_keys = set(expected) | set(rebuilt)
        section_diff = [(':'.join(k), len(expected.get(k) or b''), len(rebuilt.get(k) or b''))
                        for k in sorted(expected_keys) if expected.get(k) != rebuilt.get(k)]
        hash_value = hashlib.sha256(candidate.read_bytes()).hexdigest()
        print(f'{stage.name}: {hash_value} sections_diff={section_diff}', flush=True)
        if hash_value == expected_full_hash:
            raise SystemExit(0)
