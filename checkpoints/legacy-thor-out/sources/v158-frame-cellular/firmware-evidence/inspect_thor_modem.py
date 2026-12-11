#!/usr/bin/env python3
"""Read Thor modem/IPA firmware headers and directory entries from a FAT16 image."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


class Fat16Image:
    def __init__(self, image):
        self.image = image
        boot = self.read(0, 512)
        sector_size, sectors_per_cluster, reserved, fats, root_entries = (
            struct.unpack_from("<HBHBH", boot, 11)
        )
        sectors_per_fat, = struct.unpack_from("<H", boot, 22)
        if boot[54:62] != b"FAT16   " or sector_size not in (512, 1024, 2048, 4096):
            raise ValueError("expected a FAT16 firmware image")
        root_sectors = (root_entries * 32 + sector_size - 1) // sector_size
        root_sector = reserved + fats * sectors_per_fat
        self.cluster_size = sector_size * sectors_per_cluster
        self.data_offset = (root_sector + root_sectors) * sector_size
        self.fat = self.read(reserved * sector_size, sectors_per_fat * sector_size)
        self.root = self.read(root_sector * sector_size, root_entries * 32)

    def read(self, offset, size):
        self.image.seek(offset)
        data = self.image.read(size)
        if len(data) != size:
            raise ValueError("short FAT image read")
        return data

    def read_chain(self, cluster, limit):
        result = bytearray()
        seen = set()
        while 2 <= cluster < 0xFFF8 and len(result) < limit:
            if cluster in seen or 2 * cluster + 2 > len(self.fat):
                raise ValueError("invalid FAT cluster chain")
            seen.add(cluster)
            size = min(self.cluster_size, limit - len(result))
            offset = self.data_offset + (cluster - 2) * self.cluster_size
            result.extend(self.read(offset, size))
            cluster, = struct.unpack_from("<H", self.fat, 2 * cluster)
        return result

    @staticmethod
    def entries(directory):
        long_name_parts = []
        for offset in range(0, len(directory), 32):
            entry = directory[offset:offset + 32]
            if not entry[0]:
                break
            if entry[0] == 0xE5:
                long_name_parts.clear()
                continue
            attributes = entry[11]
            if attributes == 0x0F:
                name_bytes = entry[1:11] + entry[14:26] + entry[28:32]
                long_name_parts.insert(0, bytes(name_bytes))
                continue
            if long_name_parts:
                name = b"".join(long_name_parts).decode("utf-16-le", errors="replace")
                name = name.rstrip("\u0000\uffff")
            else:
                base = entry[:8].decode("ascii", errors="replace").rstrip()
                extension = entry[8:11].decode("ascii", errors="replace").rstrip()
                name = f"{base}.{extension}".rstrip(".")
            long_name_parts.clear()
            if not attributes & 0x08:
                cluster, size = struct.unpack_from("<HI", entry, 26)
                yield name.lower(), bool(attributes & 0x10), cluster, size

    def firmware_entries(self):
        for name, is_directory, cluster, _ in self.entries(self.root):
            if name == "image" and is_directory:
                directory = self.read_chain(cluster, limit=1024 * 1024)
                return {
                    filename: (offset, size)
                    for filename, subdirectory, offset, size in self.entries(directory)
                    if not subdirectory
                    and re.fullmatch(r"(modem|ipa_fws)\.(mdt|b[0-9]{2})", filename)
                }
        raise ValueError("missing /image firmware directory")


def inspect_mdt(image, firmware, name):
    filename = name + ".mdt"
    cluster, metadata_size = firmware[filename]
    if not 52 <= metadata_size <= 65536:
        raise ValueError(f"unexpected metadata size for {filename}")
    metadata = image.read_chain(cluster, limit=metadata_size)
    if len(metadata) != metadata_size or metadata[:6] != b"\x7fELF\x01\x01":
        raise ValueError(f"expected complete little-endian ELF32 metadata in {filename}")
    machine, = struct.unpack_from("<H", metadata, 18)
    entry_address, header_offset = struct.unpack_from("<II", metadata, 24)
    header_size, header_count = struct.unpack_from("<HH", metadata, 42)
    if header_size != 32 or header_offset + header_size * header_count > metadata_size:
        raise ValueError(f"invalid program header table in {filename}")

    load = []
    hashes = []
    fragments = []
    for index in range(header_count):
        fields = struct.unpack_from("<IIIIIIII", metadata, header_offset + index * header_size)
        kind, file_offset, _, address, file_size, memory_size, flags, _ = fields
        if ((flags >> 24) & 7) == 2:
            hashes.append({"header": index, "file_offset": file_offset, "bytes": file_size})
            continue
        if kind != 1 or not memory_size:
            continue
        load.append((address, address + memory_size, bool(flags & (1 << 27))))
        if file_size and file_offset + file_size > metadata_size:
            fragment_name = f"{name}.b{index:02d}"
            _, actual_size = firmware.get(fragment_name, (None, None))
            fragments.append((fragment_name, file_size, actual_size))

    start = min(address for address, _, _ in load)
    end = max(address for _, address, _ in load)
    return {
        "path": f"/image/{filename}",
        "metadata_bytes": metadata_size,
        "metadata_sha256": hashlib.sha256(metadata).hexdigest(),
        "elf_class": 32,
        "elf_machine": machine,
        "entry": hex(entry_address),
        "program_headers": header_count,
        "load_headers": len(load),
        "relocatable_load_headers": sum(relocatable for _, _, relocatable in load),
        "load_range": {"start": hex(start), "end_exclusive": hex(end), "span": hex(end - start)},
        "hash_headers": hashes,
        "required_external_fragments": len(fragments),
        "required_external_bytes": sum(size for _, size, _ in fragments),
        "external_fragment_size_mismatches": [
            {"file": filename, "expected_bytes": required, "directory_bytes": actual}
            for filename, required, actual in fragments if required != actual
        ],
    }


def inspect_slot(path):
    with path.open("rb") as stream:
        image = Fat16Image(stream)
        firmware = image.firmware_entries()
        return {
            "image": path.name,
            "image_bytes": path.stat().st_size,
            "firmware": [inspect_mdt(image, firmware, name) for name in ("modem", "ipa_fws")],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, nargs="+", help="firmware-only modem_a/b images")
    args = parser.parse_args()
    manifest = {
        "schema_version": 1,
        "verification": {
            "fragment_verification": "FAT directory presence and size only",
            "hash_verification": "SHA-256 of MDT metadata only",
            "secure_firmware_authentication": "not performed",
            "modem_runtime_readiness": "not tested",
        },
        "slots": [inspect_slot(path) for path in args.image],
    }
    print(json.dumps(manifest, indent=2) + "\n", end="")


if __name__ == "__main__":
    main()
