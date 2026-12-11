#!/usr/bin/env python3
"""Replace the FAT kernel and menu title in the verified Thor v158 boot image."""

import argparse
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib


PAGE = 4096
FAT_SIZE = 160 * 1024**2
SHIM_SIZE = 112
FD_SIZE = 3 * 1024**2
EFI = '::/EFI/UniXNU/'
KERNEL = EFI + 'Payloads/kernel.macho'
ADT = KERNEL + '.adt'
TOML = EFI + 'unixnu.toml'
MANIFEST = EFI + 'pong-boot-manifest.json'
REF_TITLE = b'[ui]\ntitle = "Thor v158 Frame and Cellular"'
V158_TAG = 'v158-frame-cellular'
REHEARSAL_MARKERS = ('PONG SWITCHER V158 PRODUCER SUMMARY:',
                     'THOR MODEM V158: prereqs=fdt-verified')
INSTALLER_DIGEST = '3c8ff5f6b384cd2b268667ae38ebe0cbfa5a22e3342cf2171b15b774421d0fef'
RUNTIME_PATH = re.compile(rb'/private/var/pong/libpong-ui-[a-zA-Z0-9_-]+\.dylib')


def android_layout(path):
    with path.open('rb') as image:
        header = image.read(PAGE)
        if (len(header) != PAGE or header[:8] != b'ANDROID!'
                or struct.unpack_from('<I', header, 20)[0] != 1584
                or struct.unpack_from('<I', header, 40)[0] != 4):
            raise ValueError('Expected a Thor Android boot v4 header')
        firmware_size, fat_size = struct.unpack_from('<II', header, 8)
        signature_size, = struct.unpack_from('<I', header, 1580)
        offset = PAGE + ((firmware_size + PAGE - 1) & -PAGE)
        if (not 0 < firmware_size < SHIM_SIZE + FD_SIZE or fat_size != FAT_SIZE
                or signature_size not in (0, PAGE)
                or path.stat().st_size != offset + fat_size + signature_size):
            raise ValueError('Unexpected Thor boot section lengths')
        firmware = image.read(offset - PAGE)
        image.seek(offset + fat_size)
        signature = image.read(signature_size)
    if any(firmware[firmware_size:]) or any(signature):
        raise ValueError('Expected zero-filled firmware padding and empty signature')
    decoder = zlib.decompressobj(wbits=31)
    shim_fd = decoder.decompress(firmware[:firmware_size], SHIM_SIZE + FD_SIZE + 1)
    fdt = decoder.unused_data
    if (not decoder.eof or len(shim_fd) != SHIM_SIZE + FD_SIZE or len(fdt) < 8
            or struct.unpack_from('>II', fdt) != (0xd00dfeed, len(fdt))):
        raise ValueError('Unexpected Thor gzip shim, firmware, or appended vendor FDT')
    return offset, header + firmware, signature


def fat_paths(volume):
    output = subprocess.check_output(['mdir', '-b', '-a', '-/', '-i', volume, '::/'])
    return set(output.decode().splitlines())


def fat_read(volume, name):
    return subprocess.check_output(['mcopy', '-i', volume, name, '-'])


def fat_digest(volume, name):
    with subprocess.Popen(['mcopy', '-i', volume, name, '-'], stdout=subprocess.PIPE) as child:
        digest = hashlib.file_digest(child.stdout, 'sha256').hexdigest()
        if child.wait() != 0:
            raise ValueError(f'Cannot read FAT member {name}')
        return digest


def validate_template(volume):
    members = fat_paths(volume)
    if not {KERNEL, ADT, TOML, MANIFEST}.issubset(members):
        raise ValueError('Template is missing mandatory UniXNU FAT files')
    config = fat_read(volume, TOML)
    manifest = json.loads(fat_read(volume, MANIFEST))
    if config.count(REF_TITLE) != 1:
        raise ValueError('Expected the verified v158 boot menu')
    parsed = tomllib.loads(config.decode())
    entry, = (entry for entry in parsed['entry'] if entry.get('type') == 'xnu')
    command = entry['args']
    if (entry['path'] != 'Payloads/kernel.macho' or not command.isascii()
            or len(command) > 1023 or command != manifest['boot_args']
            or manifest['format'] != 'pong-development-boot-manifest-v1'
            or manifest['board'] != 'Xiaomi 12S Ultra / Thor / SM8475'
            or not {'cpus=8', 'fb_hz=120', 'fb_copy=0', 'memlog=1'}.issubset(command.split())
            or any(word.startswith('fbscale=') for word in command.split())):
        raise ValueError('Unexpected Thor boot manifest or boot argument policy')
    return config, members, len(command)


def payloads(args):
    runtime = args.runtime_dir or args.template.parent / 'runtime'
    version = args.runtime_tag.split('-')[0]
    manifest = args.payload_manifest or runtime / f'payloads-{version}.json'
    installer = args.installer or args.template.parents[1] / 'v151-balanced-rows/runtime/thor-apps-install'
    digests = json.loads(manifest.read_bytes())
    if (not isinstance(digests, dict) or set(digests) != {'ui_sha256', 'bridge_sha256'}
            or any(not re.fullmatch('[0-9a-f]{64}', digest) for digest in digests.values())):
        raise ValueError('Invalid UI/Metal signed payload manifest')
    paths = (runtime / 'libpong-ui.dylib', runtime / 'PongMetalBridge.dylib', installer)
    contents = []
    for path, expected in zip(paths, (*map(digests.get, ('ui_sha256', 'bridge_sha256')),
                                      INSTALLER_DIGEST), strict=True):
        content = path.read_bytes()
        if not content or hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f'Signed payload digest differs for {path.name}')
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(path)], check=True)
        contents.append((path.name, content))
    return contents


def validate_kernel(args, markers):
    stage = f'/private/var/pong/libpong-ui-{args.runtime_tag}.dylib'.encode()
    files = payloads(args)
    with args.kernel.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as image:
        if len(image) < 32 or struct.unpack_from('<II', image) != (0xfeedfacf, 0x0100000c):
            raise ValueError('Expected an arm64 Mach-O prelinked kernel')
        if set(RUNTIME_PATH.findall(image)) != {stage}:
            raise ValueError('Kernel does not exclusively stage the selected UI runtime tag')
        for marker in markers:
            if image.find(marker.encode()) < 0:
                raise ValueError(f'Kernel is missing the required linked marker {marker!r}')
        for name, content in files:
            found = image.find(content)
            if found < 0 or image.find(content, found + len(content)) >= 0:
                raise ValueError(f'Expected one byte-identical embedded {name}')
    with args.kernel.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def pack(args):
    offset, prefix, signature = android_layout(args.template)
    original = f'{args.template}@@{offset}'
    config, paths, args_size = validate_template(original)
    markers = REHEARSAL_MARKERS if args.rehearsal else args.require_marker
    digest = validate_kernel(args, markers)
    same_kernel = fat_digest(original, KERNEL) == digest
    if same_kernel != args.rehearsal:
        raise ValueError('Only packaging rehearsals may use the unchanged v158 kernel')
    title = 'Thor v159 Packaging Rehearsal' if args.rehearsal else 'Thor v159 Fence and Modem'
    new_config = config.replace(REF_TITLE, f'[ui]\ntitle = "{title}"'.encode())
    with tempfile.TemporaryDirectory(prefix='pack-v159.', dir=args.output.parent) as temporary:
        stage = Path(temporary)
        candidate = stage / 'boot.img'
        config_path = stage / 'unixnu.toml'
        config_path.write_bytes(new_config)
        shutil.copyfile(args.template, candidate)
        volume = f'{candidate}@@{offset}'
        for local, remote in ((args.kernel, KERNEL), (config_path, TOML)):
            subprocess.run(['mcopy', '-o', '-i', volume, local, remote], check=True)
        if android_layout(candidate) != (offset, prefix, signature):
            raise ValueError('Android header, firmware, padding, or signature changed')
        if fat_paths(volume) != paths:
            raise ValueError('FAT file inventory differs from v158')
        for member in sorted(paths - {KERNEL, TOML}):
            if not member.endswith('/') and fat_read(volume, member) != fat_read(original, member):
                raise ValueError(f'Unexpected FAT change at {member}')
        if fat_read(volume, TOML) != new_config or fat_digest(volume, KERNEL) != digest:
            raise ValueError('Selected kernel or menu does not match its FAT readback')
        with candidate.open('r+b') as stream:
            os.fsync(stream.fileno())
        os.link(candidate, args.output)
    print(f'Verified {title}, {args_size} boot argument bytes, retained ADT, APFS manifest, '
          'firmware, signature, and all unchanged FAT members.')
    print(f'Verified embedded signed payloads and FAT kernel readback: {args.output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('template', 'kernel', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('runtime-dir', 'installer', 'payload-manifest'):
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--runtime-tag', default=V158_TAG)
    parser.add_argument('--require-marker', action='append', default=[])
    parser.add_argument('--rehearsal', action='store_true')
    args = parser.parse_args()
    for name in ('template', 'kernel'):
        setattr(args, name, getattr(args, name).resolve())
    args.output = Path(os.path.abspath(args.output))
    if args.output.exists() or args.output.is_symlink():
        parser.error('Output already exists')
    if not re.fullmatch('v[0-9]+(?:-[a-zA-Z0-9]+)+', args.runtime_tag):
        parser.error('Invalid runtime tag')
    if args.rehearsal:
        if args.require_marker or args.runtime_tag != V158_TAG:
            parser.error('The rehearsal uses the exact unchanged v158 kernel and signed payloads')
    elif len(set(args.require_marker)) < 2 or any(not marker for marker in args.require_marker):
        parser.error('Supply both new linked trace markers with --require-marker')
    pack(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
