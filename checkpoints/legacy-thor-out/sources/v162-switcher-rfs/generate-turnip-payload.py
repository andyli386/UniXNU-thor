#!/usr/bin/env python3
"""Create the assembly payload header for the versioned Thor compositor trial."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

TURNIP_RECEIPT = b'Pong Metal: handoff Turnip V162 active'


def read_payload(path, expected_name):
    if path.name != expected_name:
        raise SystemExit(f'Expected payload named {expected_name}: {path}')
    payload = path.read_bytes()
    if len(payload) < 32:
        raise SystemExit(f'Mach-O header is incomplete: {path}')
    magic, architecture, _, filetype = struct.unpack_from('<IIII', payload)
    if (magic, architecture, filetype) != (0xfeedfacf, 0x0100000c, 6):
        raise SystemExit(f'Expected an arm64 Mach-O dynamic library: {path}')
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', path], check=True)
    version = subprocess.check_output(['/usr/bin/vtool', '-show-build', path], text=True)
    if re.findall(r'^\s*platform\s+(\S+)\s*$', version, re.M) != ['IOS']:
        raise SystemExit(f'Expected the iOS platform: {path}')
    minimum, = re.findall(r'^\s*minos\s+(\d+(?:\.\d+)+)\s*$', version, re.M)
    components = tuple(map(int, minimum.split('.')))
    if components + (0,) * (3 - len(components)) > (18, 6, 2):
        raise SystemExit(f'Payload requires an iOS version newer than 18.6.2: {path}')
    return payload


def declaration(symbol, path):
    # The assembler receives a quoted path, and the C preprocessor receives
    # the entire assembly source as a separate quoted string.
    assembly = (
        '.section __TEXT,__const\n'
        '.p2align 12\n'
        f'.globl _{symbol}\n'
        f'_{symbol}:\n'
        f'.incbin {json.dumps(str(path), ensure_ascii=True)}\n'
        '.text\n'
    )
    return f'__asm__({json.dumps(assembly, ensure_ascii=True)});\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bridge', type=Path, required=True)
    parser.add_argument('--turnip', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--rehearsal', action='store_true',
                        help='validate assembly/header with the signed v159 payload')
    args = parser.parse_args()

    bridge = args.bridge.resolve(strict=True)
    turnip = args.turnip.resolve(strict=True)
    bridge_contents = read_payload(bridge, 'PongMetalBridge.dylib')
    turnip_contents = read_payload(turnip, 'libvulkan_freedreno.dylib')
    if not args.rehearsal and TURNIP_RECEIPT not in turnip_contents:
        raise SystemExit('The compositor Turnip startup receipt is missing')
    bridge_sha = hashlib.sha256(bridge_contents).hexdigest()
    turnip_sha = hashlib.sha256(turnip_contents).hexdigest()
    identifier = hashlib.sha256(bytes.fromhex(bridge_sha + turnip_sha)).hexdigest()[:16]
    basename = f'thor-metal-pool-{"rehearsal" if args.rehearsal else "v162"}-{identifier}'
    header = (
        '#pragma once\n'
        f'#define THOR_METAL_POOL_PAYLOAD_BYTES {len(bridge_contents)}u\n'
        f'#define THOR_METAL_POOL_NAME "{basename}"\n'
        f'#define THOR_TURNIP_V162_PAYLOAD_BYTES {len(turnip_contents)}u\n'
        'extern const unsigned char thor_metal_pool_payload[THOR_METAL_POOL_PAYLOAD_BYTES];\n'
        'extern const unsigned char thor_turnip_v162_payload[THOR_TURNIP_V162_PAYLOAD_BYTES];\n'
        + declaration('thor_metal_pool_payload', bridge)
        + declaration('thor_turnip_v162_payload', turnip)
    )
    metadata = {
        'directory': f'/private/var/{basename}',
        'bridge_sha256': bridge_sha,
        'turnip_sha256': turnip_sha,
        'bridge_bytes': len(bridge_contents),
        'turnip_bytes': len(turnip_contents),
        'rehearsal': args.rehearsal,
    }
    args.output.write_text(header)
    args.manifest.write_text(json.dumps(metadata, indent=2) + '\n')
    print(metadata['directory'])


if __name__ == '__main__':
    main()
