#!/usr/bin/env python3.13
"""Metal devices for one more process: the client list grows and the UI adapter keeps its own copy of the old list.

The Metal plugin (drivers/PongMetal/PongMetalPlugin.mm, selectedClient) gives a device only to a process named in
/System/Library/Extensions/PongAdrenoMetal.clients, and only if that file and PongAdrenoMetal.publish beside it are
regular, owned by root and not writable by group or others.  The UI adapter turns the GPU desktop on only when
the file it reads is exactly the list of v158 (thor_desktop_gpu_policy_ready in userland/ui_compat18.c).  The
adapter of v250 (thor/patch_adapter_clients.py) reads that list from PongAdrenoMetal.client0 instead.

    python3.13 -I thor/metal_clients.py --target-root <mounted working copy of the system window> --process Freeform
    python3.13 -I thor/metal_clients.py --target-root <mounted working copy> --set --process A --process B ...   (v251)

What it does in the working copy, all with inodes the system already owns, because the copy is mounted without
ownership and a file created there belongs to "unknown" (uid 99) on the phone, which the plugin refuses:
  1. PongAdrenoMetal.clients is renamed PongAdrenoMetal.client0: the same inode, root-owned, the old list;
  2. DefaultWallpapers~ipad.plist (root-owned, one name, read by an iPad persona only) is renamed to
     PongAdrenoMetal.clients and overwritten in place with the old list and the new process;
  3. DefaultWallpapers~ipad.plist is put back with its bytes (a new inode: "unknown" on the phone, mode 644).
Nothing else is touched.  The command of a second run changes nothing.

--set (v251) is for the windows that already hold PongAdrenoMetal.client0: PongAdrenoMetal.clients is overwritten
in place (the same inode, so still root's) with exactly the processes named, in the order given; the UI adapter
reads its own list from client0 and never sees the change.  A list with "*" is refused: it would give every
process a device.
"""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path

EXTENSIONS = Path('System/Library/Extensions')
LIST = EXTENSIONS / 'PongAdrenoMetal.clients'
ADAPTER_LIST = EXTENSIONS / 'PongAdrenoMetal.client0'
MARKER = EXTENSIONS / 'PongAdrenoMetal.publish'
OLD = 'Preferences\nbackboardd\n'
BORROWED = Path('Library/Wallpaper/DefaultWallpapers~ipad.plist')     # root-owned, one name, not read by a phone persona


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--target-root', required=True, type=Path, help='the mounted working copy of the system window')
    parser.add_argument('--process', action='append', help='the name of a process that gets a Metal device (once, or more with --set)')
    parser.add_argument('--set', action='store_true', help='the list becomes exactly the processes named (for a window that already holds PongAdrenoMetal.client0)')
    args = parser.parse_args()
    root = args.target_root
    if not args.process or (not args.set and len(args.process) != 1):
        raise SystemExit('name one process, or several with --set')
    for process in args.process:
        if not process or '\n' in process or len(process.encode()) > 64 or process == '*' or not process.replace('-', '').replace('_', '').replace('.', '').isalnum():
            raise SystemExit(f'not a process name: {process!r}')
    if len(set(args.process)) != len(args.process):
        raise SystemExit('a process is named twice')
    process = args.process[0]
    if args.set:
        return set_list(root, args.process)
    marker, clients, adapter_list, borrowed = root / MARKER, root / LIST, root / ADAPTER_LIST, root / BORROWED
    for path in (marker, clients, adapter_list):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise SystemExit(f'not a plain file: {path}')
    if marker.read_bytes() != b'1\n':
        raise SystemExit(f'{MARKER} does not say "1\\n": the GPU desktop is not published in this window')
    if adapter_list.exists():
        if not clients.exists():
            raise SystemExit(f'{ADAPTER_LIST.name} is there and {LIST.name} is not: nothing to do or repair by hand')
        have = clients.read_bytes().decode()
        lines = have.split('\n')
        if have.endswith('\n') and lines[:-1] == OLD.split('\n')[:-1] + [process] and adapter_list.read_bytes() == OLD.encode():
            print(f'nothing to do: {LIST.name} already names {process} and {ADAPTER_LIST.name} holds the list of v158')
            return
        raise SystemExit(f'{LIST.name} holds {have!r}: this tool adds {process} to the list of v158 only')
    if clients.read_bytes() != OLD.encode():
        raise SystemExit(f'{LIST} is not the list of v158 ({OLD!r}): {clients.read_bytes()!r}')
    if not borrowed.is_file() or borrowed.is_symlink() or borrowed.stat().st_nlink != 1:
        raise SystemExit(f'{BORROWED} is not a file with one name')
    keep = borrowed.read_bytes()
    keep_mode = borrowed.stat().st_mode & 0o777
    inode = clients.stat().st_ino
    os.rename(clients, adapter_list)
    try:
        os.rename(borrowed, clients)
        clients.chmod(0o600)
        clients.write_bytes((OLD + process + '\n').encode())
        clients.chmod(0o644)
    except BaseException:
        os.rename(adapter_list, clients)                    # the window is as it was
        raise
    clone = ctypes.CDLL('/usr/lib/libSystem.dylib', use_errno=True).clonefile
    clone.argtypes, clone.restype = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32], ctypes.c_int
    if clone(os.fsencode(root / 'System/Library/CoreServices/SystemVersion.plist'), os.fsencode(borrowed), 0) != 0:
        raise SystemExit(f'{BORROWED} was not put back: clonefile failed with {os.strerror(ctypes.get_errno())}; '
                         f'copy it by hand from the iPad restore before the window is used')
    borrowed.chmod(0o600)
    borrowed.write_bytes(keep)
    borrowed.chmod(keep_mode)
    assert adapter_list.stat().st_ino == inode and adapter_list.read_bytes() == OLD.encode()
    assert clients.read_bytes() == (OLD + process + '\n').encode() and clients.stat().st_nlink == 1
    assert borrowed.read_bytes() == keep and (borrowed.stat().st_mode & 0o777) == keep_mode
    assert marker.read_bytes() == b'1\n'
    for path in (marker, clients, adapter_list, borrowed):
        assert not path.stat().st_mode & 0o022, path
    print(f'{LIST.name}: {OLD!r} + {process!r} (sha256 {digest(clients)[:16]}…, the inode of {BORROWED.name}); '
          f'{ADAPTER_LIST.name}: the list of v158 on the inode {LIST.name} had; {BORROWED.name} put back '
          f'({len(keep)} bytes, a new inode)')


def set_list(root, processes):
    """--set: the list becomes exactly these processes; the file keeps its inode and owner"""
    marker, clients, adapter_list = root / MARKER, root / LIST, root / ADAPTER_LIST
    for path in (marker, clients, adapter_list):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise SystemExit(f'not a plain file: {path}')
    if marker.read_bytes() != b'1\n':
        raise SystemExit(f'{MARKER} does not say "1\\n": the GPU desktop is not published in this window')
    if not adapter_list.is_file() or adapter_list.read_bytes() != OLD.encode():
        raise SystemExit(f'{ADAPTER_LIST.name} does not hold the list of v158: the UI adapter would compare its list with this one')
    before = clients.read_bytes()
    wanted = ('\n'.join(processes) + '\n').encode()
    inode = clients.stat().st_ino
    if before == wanted:
        print(f'nothing to do: {LIST.name} already holds {wanted!r}')
        return
    clients.chmod(0o600)
    clients.write_bytes(wanted)
    clients.chmod(0o644)
    assert clients.stat().st_ino == inode and clients.read_bytes() == wanted and clients.stat().st_nlink == 1
    assert not clients.stat().st_mode & 0o022 and adapter_list.read_bytes() == OLD.encode()
    print(f'{LIST.name}: {wanted!r} on the inode it had (sha256 {digest(clients)[:16]}…); before: {before!r}')


if __name__ == '__main__':
    main()
