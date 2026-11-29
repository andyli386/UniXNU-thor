#!/usr/bin/env python3.13
"""The UI adapter of v250: the v158 adapter with one byte changed and signed again.

Metal devices are given only to the processes named in /System/Library/Extensions/PongAdrenoMetal.clients (the
plugin's selectedClient), and the adapter turns the GPU desktop on only when that file is exactly
"Preferences\\nbackboardd\\n" (thor_desktop_gpu_policy_ready).  To let one more process, Freeform, have a device the
list has to grow, so the adapter is made to read the old list from another file of the same directory:
in its one literal "/System/Library/Extensions/PongAdrenoMetal.clients" the last letter becomes "0".  Both files
travel in the OS patch of v250: the list with Freeform, and PongAdrenoMetal.client0 with the old list.

    python3.13 -I thor/patch_adapter_clients.py [--check-only]

Reads inputs/signed/libpong-ui.dylib (v158, its digest is asserted), writes inputs/signed/libpong-ui-v250.dylib,
signs it ad hoc with the identifier v158 had, and proves: the signature verifies, and outside the code signature
exactly one byte differs; imports, exported and local symbols, load commands and segments are those of v158.
"""
import argparse
import hashlib
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]                 # <root>: this file is <root>/src/UniXNU-thor/thor/
OLD = ROOT / 'inputs/signed/libpong-ui.dylib'
NEW = ROOT / 'inputs/signed/libpong-ui-v250.dylib'
OLD_SHA = 'a3dc47b69b433eb65d3cf831f55cca602397f4bec4fcf3df5337e6f2115122bf'
LITERAL = b'/System/Library/Extensions/PongAdrenoMetal.clients\0'
PATCHED = b'/System/Library/Extensions/PongAdrenoMetal.client0\0'
EXPECTED_BYTES = 262608


def run(*args):
    return subprocess.run(args, capture_output=True, check=True).stdout


def signature_span(data):
    """file offset and size of the code signature: the load command that says where it is"""
    assert data[:4] == b'\xcf\xfa\xed\xfe', 'not a 64-bit Mach-O'
    ncmds = struct.unpack_from('<I', data, 16)[0]
    at, span = 32, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, at)
        if cmd == 0x1d:                                  # LC_CODE_SIGNATURE
            span = struct.unpack_from('<II', data, at + 8)
        at += size
    assert span and span[0] + span[1] == len(data), 'the signature is not the end of the file'
    return span


def described(path):
    """what codesign says of a file: no path and no hash of the code, both change with the byte"""
    text = subprocess.run(['codesign', '-dvvv', str(path)], capture_output=True).stderr.decode()
    drop = ('Executable=', 'CDHash=', 'CandidateCDHash', 'CMSDigest=')     # the code's own hash changes with the byte
    return sorted(line.strip() for line in text.splitlines()
                  if not line.strip().startswith(drop) and str(path) not in line and '=sha256' not in line)


def identifier_of(path):
    text = subprocess.run(['codesign', '-dv', str(path)], capture_output=True, check=True).stderr.decode()
    return [line for line in text.splitlines() if line.startswith('Identifier=')][0].split('=', 1)[1].strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--check-only', action='store_true', help='only prove the file that exists')
    args = parser.parse_args()
    old = OLD.read_bytes()
    assert hashlib.sha256(old).hexdigest() == OLD_SHA, 'inputs/signed/libpong-ui.dylib is not the v158 adapter'
    assert len(old) == EXPECTED_BYTES and old.count(LITERAL) == 1 and old.count(PATCHED) == 0, 'the literal is not there exactly once'
    start, size = signature_span(old)
    at = old.index(LITERAL)
    assert at + len(LITERAL) <= start, 'the literal lies in the signature'
    byte = at + len(PATCHED) - 2                         # the last letter before the terminating zero
    assert old[byte:byte + 1] == b's' and PATCHED[byte - at:byte - at + 1] == b'0'
    identifier = identifier_of(OLD)
    if not args.check_only:
        new = old[:at] + PATCHED + old[at + len(PATCHED):]
        NEW.write_bytes(new)
        run('codesign', '-f', '-s', '-', '--pagesize', '4096', '--identifier', identifier, str(NEW))     # as v158 was signed
    new = NEW.read_bytes()
    assert len(new) == len(old) == EXPECTED_BYTES, 'the signed file has another length'
    assert [i for i in range(start) if new[i] != old[i]] == [byte], 'outside the signature another byte differs'
    assert new[at:at + len(PATCHED)] == PATCHED and new.count(LITERAL) == 0 and new.count(PATCHED) == 1
    run('codesign', '--verify', '--strict', str(NEW))
    assert identifier_of(NEW) == identifier, 'the identifier changed'
    assert described(OLD) == described(NEW), 'codesign describes the two files differently:\n' + \
        '\n'.join(described(OLD)) + '\n---\n' + '\n'.join(described(NEW))
    def otool(flags, path):                                   # without the lines that name the file
        return [line for line in run('otool', *flags, str(path)).splitlines() if path.name.encode() not in line]
    for flags in (['-L'], ['-l'], ['-hv'], ['-D']):
        assert otool(flags, OLD) == otool(flags, NEW), f'otool {flags} differs'
    for flags in (['-jU'], ['-jm'], ['-gjU']):
        assert run('nm', *flags, str(OLD)) == run('nm', *flags, str(NEW)), f'nm {flags} differs'
    assert run('size', str(OLD)).split()[1:] == run('size', str(NEW)).split()[1:], 'the segments differ'
    assert run('lipo', '-archs', str(NEW)).split() == [b'arm64'], 'not a thin arm64 file'
    print(f'{NEW.name}: {len(new)} bytes, sha256 {hashlib.sha256(new).hexdigest()}')
    print(f'one byte at {byte:#x} differs from v158 outside the signature; identifier {identifier}')
    print('the signature verifies; imports, exports, symbols, load commands and segments are those of v158')


if __name__ == '__main__':
    main()
