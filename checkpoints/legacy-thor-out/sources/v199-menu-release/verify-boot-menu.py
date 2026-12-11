#!/usr/bin/env python3
"""Verify the actual Thor Android v4 FAT menu against the Darwin 24 arm64 ABI."""
import argparse
import json
import re
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
SCRIPTS = PROJECT / 'UniXNU-pong/scripts'
sys.path.insert(0, str(SCRIPTS))
from pong_boot_command_line import LIMIT, require_fits

pack = runpy.run_path(str(SCRIPTS / 'pack-thor-boot.py'))
LOADER_HEADER = PROJECT / 'uefi-pong/Platforms/Nothing/DarwinBootPkg/Driver/BootArgs.h'
XNU_HEADER = PROJECT / 'UniXNU-pong/refer/ipados18/xnu-11417.140.69/pexpert/pexpert/arm64/boot.h'


def verify_abi():
    for header, macro in ((LOADER_HEADER, 'DARWIN_BOOT_LINE_LENGTH'),
                          (XNU_HEADER, 'BOOT_LINE_LENGTH')):
        source = header.read_text()
        value = re.search(rf'^#define\s+{macro}\s+(\d+)\s*$', source, re.MULTILINE)
        if not value or int(value[1]) != LIMIT + 1 or f'CommandLine[{macro}]' not in source:
            raise ValueError(f'{header}: command-line ABI disagrees with {LIMIT + 1}-byte guard')


def validate_menu(menu, manifest):
    entries = [entry for entry in menu.get('entry', [])
               if entry.get('enabled', True) and entry.get('type') == 'xnu']
    if not entries:
        raise ValueError('no enabled XNU entries in final FAT menu')
    default = menu.get('boot', {}).get('default')
    rows = []
    for index, entry in enumerate(entries):
        name = entry.get('id', f'XNU entry {index}')
        base = entry.get('args', '')
        if not isinstance(base, str):
            raise ValueError(f'{name}: args must be a string')
        variants = [('base', base)]
        if 'confirm_args' in entry or 'confirm_titles' in entry:
            titles, extras = entry.get('confirm_titles'), entry.get('confirm_args')
            if not (isinstance(entry.get('confirm'), str) and isinstance(titles, list)
                    and isinstance(extras, list) and len(titles) == len(extras) and titles
                    and all(isinstance(s, str) for s in titles + extras)):
                raise ValueError(f'{name}: invalid confirmation choices')
            # Main.c appends one literal space, even if either side is empty.
            variants.extend((title, base + ' ' + extra) for title, extra in zip(titles, extras))
        for variant, command in variants:
            try:
                count = require_fits(command)
            except ValueError as err:
                raise ValueError(f'{name} [{variant}]: {err}') from err
            rows.append({'entry': name, 'choice': variant, 'argument_bytes': count})
    defaults = [entry for entry in entries if entry.get('id') == default]
    manifest_entries = defaults or entries
    if manifest.get('boot_args') not in [entry.get('args', '') for entry in manifest_entries]:
        raise ValueError('FAT manifest boot_args disagrees with XNU menu')
    return rows


def verify_image(image):
    verify_abi()
    _, _, offset, _ = pack['read_layout'](image)
    volume = f'{image}@@{offset}'
    read = pack['read_member']
    menu = tomllib.loads(read(volume, pack['TOML']).decode('utf-8'))
    manifest = json.loads(read(volume, pack['EFI'] + 'pong-boot-manifest.json'))
    return validate_menu(menu, manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    try:
        rows = verify_image(args.image)
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        parser.exit(1, f'{args.image}: {err}\n')
    print(json.dumps({'image': str(args.image), 'max_argument_bytes': LIMIT, 'entries': rows}))


if __name__ == '__main__':
    main()
