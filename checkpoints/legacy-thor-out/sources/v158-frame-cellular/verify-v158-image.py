#!/usr/bin/env python3
"""Verify the v158 Android container, retained payloads, and paired kernel on the host."""

import argparse
import hashlib
import json
import mmap
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tomllib
import zlib


PAGE = 4096
FAT_BYTES = 160 * 1024**2
SHIM_BYTES = 112
FD_BYTES = 3 * 1024**2
EFI = '::/EFI/UniXNU/'
KERNEL = EFI + 'Payloads/kernel.macho'
ADT = KERNEL + '.adt'
TOML = EFI + 'unixnu.toml'
MANIFEST = EFI + 'pong-boot-manifest.json'
INSTALLER_SHA256 = '3c8ff5f6b384cd2b268667ae38ebe0cbfa5a22e3342cf2171b15b774421d0fef'
PAYLOAD_NAMES = ('UI runtime', 'Metal bridge', 'application installer')
RUNTIME_TAG = 'v158-frame-cellular'
STALE_RUNTIME_TAG = 'v157-switcher-timeline'
TRACE_MARKERS = ('PONG SWITCHER V158 PRODUCER SUMMARY:', 'THOR MODEM V158: prereqs=fdt-verified')


def boot_layout(path):
    with path.open('rb') as stream:
        header = stream.read(PAGE)
        if len(header) != PAGE or header[:8] != b'ANDROID!' or struct.unpack_from('<I', header, 40)[0] != 4:
            raise ValueError('Expected an Android boot v4 image')
        firmware_size, fat_size = struct.unpack_from('<II', header, 8)
        signature_size = struct.unpack_from('<I', header, 1580)[0]
        fat_offset = PAGE + ((firmware_size + PAGE - 1) & -PAGE)
        if not 0 < firmware_size < SHIM_BYTES + FD_BYTES or fat_size != FAT_BYTES:
            raise ValueError('Unexpected Thor firmware or FAT size')
        if signature_size not in (0, PAGE) or path.stat().st_size != fat_offset + fat_size + signature_size:
            raise ValueError('Unexpected signature region or truncated Thor image')
        payload = stream.read(firmware_size)
        stream.seek(fat_offset + fat_size)
        if any(stream.read(signature_size)):
            raise ValueError('Expected the retained empty Thor signature region')
    return fat_offset, payload


def firmware_members(payload):
    decoder = zlib.decompressobj(wbits=31)
    segment = decoder.decompress(payload, SHIM_BYTES + FD_BYTES + 1)
    tail = decoder.unused_data
    if (not decoder.eof or len(segment) != SHIM_BYTES + FD_BYTES or len(tail) < 8
            or tail[:4] != bytes.fromhex('d00dfeed') or struct.unpack_from('>I', tail, 4)[0] != len(tail)):
        raise ValueError('Invalid Thor firmware shim, FD, or vendor FDT')
    return segment[:SHIM_BYTES], segment[SHIM_BYTES:], tail


def member_command(image, offset, member):
    return ['mcopy', '-i', f'{image}@@{offset}', member, '-']


def member_data(image, offset, member):
    return subprocess.check_output(member_command(image, offset, member))


def kernel_hash(image, offset):
    with subprocess.Popen(member_command(image, offset, KERNEL), stdout=subprocess.PIPE) as child:
        digest = hashlib.file_digest(child.stdout, 'sha256').hexdigest()
        if child.wait() != 0:
            raise ValueError('Cannot read the packed kernel from the FAT image')
        return digest


def boot_entry(config_bytes):
    config = tomllib.loads(config_bytes.decode())
    entry, = (entry for entry in config['entry'] if entry['type'] == 'xnu')
    return config, entry


def runtime_inputs(runtime, bridge, installer, manifest):
    digests = json.loads(manifest.read_bytes())
    if (not isinstance(digests, dict) or set(digests) != {'ui_sha256', 'bridge_sha256'}
            or any(not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)
                   for digest in digests.values())):
        raise ValueError('Invalid v158 signed payload manifest')
    payloads = (runtime.read_bytes(), bridge.read_bytes(), installer.read_bytes())
    expected_digests = (digests['ui_sha256'], digests['bridge_sha256'], INSTALLER_SHA256)
    for name, payload, expected in zip(PAYLOAD_NAMES, payloads, expected_digests, strict=True):
        if not payload:
            raise ValueError(f'Missing bytes for {name}')
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f'{name} differs from its signed input digest')
    return payloads


def validate_kernel(kernel, payloads, runtime_tag):
    stage = f'/private/var/pong/libpong-ui-{runtime_tag}.dylib'.encode()
    stale_stage = f'/private/var/pong/libpong-ui-{STALE_RUNTIME_TAG}.dylib'.encode()
    with kernel.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as image:
        if len(image) < 32 or struct.unpack_from('<II', image) != (0xfeedfacf, 0x0100000c):
            raise ValueError('Expected an arm64 Mach-O prelinked kernel')
        for marker in TRACE_MARKERS:
            if image.find(marker.encode()) < 0:
                raise ValueError(f'Prelinked kernel lacks the v158 trace marker {marker!r}')
        if image.find(stage) < 0:
            raise ValueError(f'Prelinked kernel lacks the selected runtime tag {runtime_tag!r}')
        if image.find(stale_stage) >= 0:
            raise ValueError('Prelinked kernel still stages the v157 runtime')
        for name, payload in zip(PAYLOAD_NAMES, payloads, strict=True):
            found = image.find(payload)
            if found < 0 or image.find(payload, found + len(payload)) >= 0:
                raise ValueError(f'Expected one byte-identical embedded {name}')


def verify(args):
    payloads = runtime_inputs(args.runtime, args.bridge, args.installer, args.payload_manifest)
    validate_kernel(args.kernel, payloads, args.runtime_tag)
    offset, firmware = boot_layout(args.image)
    ref_offset, ref_firmware = boot_layout(args.reference_image)
    shim, fd, fdt = firmware_members(firmware)
    ref_shim, ref_fd, ref_fdt = firmware_members(ref_firmware)
    if shim != ref_shim or fdt != ref_fdt or fd != ref_fd or fd != args.firmware.read_bytes():
        raise ValueError('Thor shim, retained v137 firmware or vendor FDT differs from the reference')
    config, entry = boot_entry(member_data(args.image, offset, TOML))
    ref_config, ref_entry = boot_entry(member_data(args.reference_image, ref_offset, TOML))
    if (config['ui']['title'] != args.menu_title or entry.get('path') != 'Payloads/kernel.macho'
            or config['boot']['timeout'] != ref_config['boot']['timeout']):
        raise ValueError('Unexpected v158 menu title or kernel executable path')
    command = entry['args']
    words = command.split()
    if command != ref_entry['args'] or not command.isascii() or len(command.encode()) > 1023:
        raise ValueError('Boot arguments changed from the verified v157 policy')
    if not {'cpus=8', 'fb_hz=120', 'fb_copy=0', 'memlog=1'}.issubset(words):
        raise ValueError('Missing required Thor boot arguments')
    if any(word.split('=', 1)[0] == 'fbscale' for word in words):
        raise ValueError('Unexpected legacy fbscale argument')
    if member_data(args.image, offset, MANIFEST) != member_data(args.reference_image, ref_offset, MANIFEST):
        raise ValueError('Boot manifest or APFS root binding differs from v157')
    adt = member_data(args.image, offset, ADT)
    if adt != args.retained_adt.read_bytes():
        raise ValueError('FAT ADT readback differs from the staged v158 ADT')
    # Rebuild the expected ADT from the prior image. This requires the retained
    # cellular profile to match Recovery and checks all remaining bytes as well.
    prepare = runpy.run_path(str(args.modem_helper))['prepare']
    baseline = member_data(args.reference_image, ref_offset, ADT)
    cellular_helpers = runpy.run_path(str(args.cellular_helper))
    nodes = cellular_helpers['parse_adt'](adt)
    chosen = nodes.get('/chosen', {})
    if (chosen.pop('thor-modem-prereqs', None) is None
            or cellular_helpers['emit'](nodes, '/') != baseline):
        raise ValueError('Removing the v158 modem prerequisites must reproduce the exact v157 ADT')
    if adt != prepare(baseline, args.recovery_dtb, cellular_helpers):
        raise ValueError('The v158 ADT must add only the Recovery-derived modem prerequisites to v157')
    with args.kernel.open('rb') as stream:
        expected_kernel = hashlib.file_digest(stream, 'sha256').hexdigest()
    if kernel_hash(args.image, offset) != expected_kernel:
        raise ValueError('FAT kernel readback differs from the selected v158 prelinked kernel')
    print(f'Verified {args.menu_title} Android v4 image with retained firmware, '
          f'{len(command.encode())} boot argument bytes, Recovery-derived ADT contract, '
          'and the exact embedded UI runtime, Metal bridge and application installer.')
    print('Host verification complete. Boot and runtime behavior require an independent Thor test.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fat-offset', type=Path)
    mode.add_argument('--check-inputs', nargs=4, type=Path,
                      metavar=('RUNTIME', 'BRIDGE', 'INSTALLER', 'PAYLOAD_MANIFEST'))
    path_options = ('image', 'kernel', 'reference-image', 'retained-adt', 'firmware', 'runtime', 'bridge',
                    'installer', 'payload-manifest', 'modem-helper', 'cellular-helper', 'recovery-dtb')
    for name in path_options:
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--menu-title')
    parser.add_argument('--runtime-tag', choices=(RUNTIME_TAG,))
    args = parser.parse_args()
    if args.fat_offset:
        print(boot_layout(args.fat_offset)[0])
        return
    if args.check_inputs:
        runtime_inputs(*args.check_inputs)
        print('Verified digests for the staged v158 UI runtime and Metal bridge, and the v151 installer.')
        return
    required_options = path_options + ('menu-title', 'runtime-tag')
    if any(getattr(args, key.replace('-', '_')) is None for key in required_options):
        parser.error('Full verification requires image, kernel, retained inputs, title and runtime tag')
    verify(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
