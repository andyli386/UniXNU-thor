"""Rebase signed Metal and Turnip includes in a cloned Thor build."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys


PAYLOADS = {
    'PongMetalBridge.dylib': 'THOR_METAL_POOL_PAYLOAD_BYTES',
    'libvulkan_freedreno.dylib': 'THOR_TURNIP_V162_PAYLOAD_BYTES',
}
INCBIN = re.compile(r'\.incbin \\"([^"\\]+)\\"')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').digest()


def prepare(previous, destination):
    if previous == destination:
        raise ValueError('Expected distinct reference and cloned build directories')
    for name in PAYLOADS:
        local = destination / 'runtime' / name
        original = previous / 'runtime' / name
        if local.is_symlink() or not local.is_file() or digest(local) != digest(original):
            raise ValueError(f'Signed payload differs from the reference build: {local}')
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(local)], check=True)

    template = destination / 'runtime/thor_metal_pool_payload.h'
    generated = destination / 'build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h'
    headers = [template] + ([generated] if generated.exists() else [])
    changes = []
    for header in headers:
        if header.resolve(strict=True) != header:
            raise ValueError(f'Expected an independent header in the cloned build: {header}')
        old_text = header.read_text()
        text = old_text
        includes = INCBIN.findall(text)
        if len(includes) != len(PAYLOADS):
            raise ValueError(f'Unexpected .incbin entries in {header}')
        for name, define in PAYLOADS.items():
            old, new = previous / 'runtime' / name, destination / 'runtime' / name
            matches = [entry for entry in includes if entry in {str(old), str(new)}]
            length = re.findall(rf'^#define {define} (\d+)u$', text, re.MULTILINE)
            if len(matches) != 1 or length != [str(new.stat().st_size)]:
                raise ValueError(f'Unexpected payload path or size for {name} in {header}')
            text = text.replace(matches[0], str(new))
        if set(INCBIN.findall(text)) != {str(destination / 'runtime' / name) for name in PAYLOADS}:
            raise ValueError(f'Unresolved payload in {header}')
        if text != old_text:
            changes.append((header, text))
    for header, text in changes:
        replacement = header.with_suffix(header.suffix + '.new')
        replacement.write_text(text)
        replacement.replace(header)
    print(f'Verified two signed payloads across {len(headers)} staging headers, rebased {len(changes)}.')


if __name__ == '__main__':
    prepare(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve(strict=True))
