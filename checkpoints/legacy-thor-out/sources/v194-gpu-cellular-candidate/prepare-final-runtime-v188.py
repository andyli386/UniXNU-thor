"""Stage the two accepted signed v188 libraries for the final isolated kernel build."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

out = Path(__file__).resolve().parent
def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

payloads = {}
proofs = {}
for kind, name in [('metal', 'PongMetalBridge.dylib'), ('turnip', 'libvulkan_freedreno.dylib')]:
    path = out / 'runtime' / name
    receipt = out / 'runtime-build' / f'verified-{kind}-v188.json'
    proof = json.loads(receipt.read_text())
    expected = {'bytes': path.stat().st_size, 'sha256': sha(path)}
    if (path.resolve(strict=True) != path or Path(proof['path']).resolve(strict=True) != path
            or not proof.get('strict_codesign') or proof.get('deployable') is False
            or any(proof.get(key) != value for key, value in expected.items())):
        raise SystemExit('Rejected final runtime receipt: ' + str(receipt))
    if expected['sha256'] == sha(out.parent / 'v187-cellular/runtime' / name):
        raise SystemExit('Final runtime still matches inherited v187 payload: ' + name)
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(path)], check=True)
    payloads[name] = expected
    proofs[str(receipt.relative_to(out))] = sha(receipt)

identity = hashlib.sha256(json.dumps(payloads, sort_keys=True).encode()).hexdigest()[:16]
directory = 'thor-metal-pool-v188-' + identity
header = out / 'runtime/thor_metal_pool_payload.h'
text = header.read_text()
for name, define in [('PongMetalBridge.dylib', 'THOR_METAL_POOL_PAYLOAD_BYTES'),
                     ('libvulkan_freedreno.dylib', 'THOR_TURNIP_V162_PAYLOAD_BYTES')]:
    text, count = re.subn(r'^#define ' + define + r' \d+u$',
                         f'#define {define} {payloads[name]["bytes"]}u', text, flags=re.M)
    if count != 1:
        raise SystemExit('Unexpected payload length macro')
text, count = re.subn(r'^#define THOR_METAL_POOL_NAME "[^"]+"$',
                     f'#define THOR_METAL_POOL_NAME "{directory}"', text, flags=re.M)
if count != 1:
    raise SystemExit('Unexpected runtime directory macro')
for name in payloads:
    if text.count(str(out / 'runtime' / name)) != 1:
        raise SystemExit('Expected candidate-only .incbin input: ' + name)
header.write_text(text)
manifest = {'payloads': payloads, 'directory': directory, 'header_sha256': sha(header),
            'intermediate_only': False, 'runtime_build_receipts_sha256': proofs}
(out / 'v188-patches/runtime.json').write_text(json.dumps(manifest, indent=2) + '\n')
(out / 'runtime/verified.ready').write_text(json.dumps(proofs, sort_keys=True) + '\n')
print('Prepared final signed runtime payloads and unique directory:', directory)
