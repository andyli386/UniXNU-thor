#!/usr/bin/env python3
"""Keep every allocated sector of the released v202 B FAT and trim its free tail."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
RELEASE = HERE.parent
SOURCE = RELEASE / "boot-thor-unixnu-v202-b-software.img"
DEST = HERE / "boot-thor-unixnu-v202-b-software-compact.img"
SOURCE_SHA = "68d90a081441d5a504d8583f09fbd29e1e94560cc602408d97d6199a618a056b"
PAGE = 4096
SECTOR = 512

def check(ok, why):
    if not ok:
        raise ValueError(why)

def sha(value):
    return hashlib.sha256(value).hexdigest()

def up(n, unit):
    return (n + unit - 1) // unit * unit

def u16(data, offset):
    return struct.unpack_from("<H", data, offset)[0]

def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]

source = SOURCE.read_bytes()
check(sha(source) == SOURCE_SHA, "unexpected published B digest")
package = runpy.run_path(str(RELEASE / "package-v202.py"))
offset, _, original_signature = package["FAT"]["android_layout"](SOURCE)
check(original_signature == bytes(PAGE), "unexpected signature area")
old_size = u32(source, 12)
old_end = offset + old_size
expected_header = bytearray(source[:offset])
boot = bytearray(source[offset:offset + SECTOR])
check(u16(boot, 11) == SECTOR and boot[510:] == b"\x55\xaa" and boot[43:54] == b"UNIXNU     " and boot[54:62] == b"FAT16   ", "unrecognized UniXNU FAT")
spc, reserved, copies, entries, table_sectors = boot[13], u16(boot, 14), boot[16], u16(boot, 17), u16(boot, 22)
check(u16(boot, 19) == 0 and u32(boot, 32) * SECTOR == old_size and copies == 2, "unexpected FAT geometry")
root_sectors = up(entries * 32, SECTOR) // SECTOR
first_data = reserved + copies * table_sectors + root_sectors
table_start = offset + reserved * SECTOR
table_bytes = table_sectors * SECTOR
table = source[table_start:table_start + table_bytes]
check(table == source[table_start + table_bytes:table_start + 2 * table_bytes], "FAT copies inconsistent")
fat = [v for (v,) in struct.iter_unpack("<H", table)]
old_clusters = (old_size // SECTOR - first_data) // spc
check(4085 <= old_clusters < 65525 and not any(fat[old_clusters + 2:]), "original FAT range")
last = max(i for i in range(2, old_clusters + 2) if fat[i])
for value in fat[2:last + 1]:
    check(2 <= value <= last or 0xfff8 <= value <= 0xffff, "unexpected free, reserved, or out-of-range cluster link")
new_size = up((first_data + (last - 1) * spc) * SECTOR, PAGE)
new_sectors = new_size // SECTOR
clusters = (new_sectors - first_data) // spc
check(4085 <= clusters < 65525 and 0 <= clusters + 1 - last < PAGE // SECTOR and new_size < old_size, "invalid compact extent")
struct.pack_into("<I", expected_header, 12, new_size)
struct.pack_into("<I", boot, 32, new_sectors)
with tempfile.NamedTemporaryFile(dir=HERE, suffix=".tmp", delete=False) as f:
    candidate = Path(f.name)
    f.write(expected_header)
    f.write(boot)
    f.write(memoryview(source)[offset + SECTOR:offset + new_size])
    f.write(original_signature)
try:
    new = candidate.read_bytes()
    check(len(new) == offset + new_size + PAGE, "v4 length/alignment")
    check(new[:12] == source[:12] and new[16:offset + 32] == source[16:offset + 32]
          and new[offset + 36:offset + new_size] == source[offset + 36:offset + new_size], "unexpected prefix changes")
    check(u32(new, 12) == new_size and u32(new, offset + 32) == new_sectors and new[-PAGE:] == source[old_end:] == original_signature, "header/FAT/signature mismatch")
    read = package["FAT"]
    def volume(path):
        return str(path) + "@@" + str(offset)
    a, b = volume(SOURCE), volume(candidate)
    paths = read["fat_paths"](a)
    check(paths == read["fat_paths"](b), "FAT member names differ")
    digests = {}
    for name in sorted(paths):
        if not name.endswith("/"):
            digests[name] = read["fat_digest"](b, name)
            check(digests[name] == read["fat_digest"](a, name), "FAT file changed: " + name)
    receipt = json.loads((RELEASE / "BUILD-B.json").read_bytes())
    menu = tomllib.loads(package["read_member"](b, "TOML").decode())
    check(menu["boot"] == {"timeout": 2, "default": "xnu"} and menu["ui"]["title"] == "Thor v202 B - software compositor", "wrong menu defaults")
    check(digests["::/EFI/UniXNU/Payloads/kernel.macho"] == receipt["kernel_sha256"], "kernel diverges from release")
    for name, expected in receipt["runtime"].items():
        file = (RELEASE / "runtime" / name)
        if file.is_file():
            with file.open("rb") as payload:
                check(hashlib.file_digest(payload,"sha256").hexdigest() == expected["sha256"], "unexpected runtime " + name)
            subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(file)], check=True)
    with tempfile.NamedTemporaryFile(dir=HERE, suffix=".fat") as tmpfat:
        tmpfat.write(memoryview(new)[offset:offset + new_size])
        tmpfat.flush()
        fsck = subprocess.run(["/sbin/fsck_msdos", "-n", tmpfat.name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    check(fsck.returncode == 0, fsck.stdout)
    if DEST.exists():
        check(DEST.read_bytes() == new, "different existing compact image")
    else:
        os.rename(candidate, DEST)
    report = dict(image=DEST.name, image_sha256=sha(new), image_bytes=len(new), source_sha256=SOURCE_SHA,
                  source_bytes=len(source), fat_bytes=new_size, source_fat_bytes=old_size, fat_sectors=new_sectors,
                  fat_offset=offset, last_used_cluster=last, used_clusters=last-1, menu=menu["boot"],
                  variant=menu["ui"]["title"], kernel_sha256=receipt["kernel_sha256"], android_signature_bytes=len(original_signature),
                  firmware_region_sha256=sha(source[PAGE:offset]), members=digests, fsck=fsck.stdout,
                  comparison="v4 header byte field at 12, FAT sector count at BPB+32, and removal of unallocated FAT tail only")
    (HERE / "compact-verified.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k:report[k] for k in ["image","image_sha256","image_bytes","fat_bytes","last_used_cluster","fsck"]},indent=2))
finally:
    candidate.unlink(missing_ok=True)
