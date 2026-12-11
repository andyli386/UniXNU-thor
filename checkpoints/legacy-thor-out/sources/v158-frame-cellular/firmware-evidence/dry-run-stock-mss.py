#!/usr/bin/env python3
"""Check the real Pong MDT loader on stock Thor slot firmware without device access."""

import argparse
import ctypes as c
import hashlib
import struct
from pathlib import Path

from inspect_thor_modem import Fat16Image


class Segment(c.Structure):
    _fields_ = [(key, c.c_uint64) for key in ("file_offset", "file_size", "memory_size", "address")]
    _fields_ += [("flags", c.c_uint32), ("load", c.c_uint8)]


class Image(c.Structure):
    _fields_ = [
        ("elf64", c.c_uint8), ("count", c.c_uint32), ("segment", Segment * 64),
        ("hash", c.c_int), ("header_size", c.c_uint64), ("min_address", c.c_uint64),
        ("max_address", c.c_uint64), ("relocatable", c.c_uint8), ("file_size", c.c_uint64),
    ]


class Piece(c.Structure):
    _fields_ = [("offset", c.c_uint64), ("size", c.c_uint64)]


class Split(c.Structure):
    _fields_ = [("count", c.c_uint32), ("piece", Piece * 64), ("size", c.c_uint64)]


Read = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_uint64, c.c_void_p, c.c_size_t)
PieceRead = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_uint, c.c_uint64, c.c_void_p, c.c_size_t)


def configure(library):
    loader = c.CDLL(str(library))
    loader.qcom_mdt_split.argtypes = [c.POINTER(Split), c.c_char_p, c.c_size_t]
    loader.qcom_mdt_split_read.argtypes = [c.POINTER(Split), PieceRead, c.c_void_p,
                                         c.c_uint64, c.c_void_p, c.c_size_t]
    loader.qcom_mdt_parse.argtypes = [c.POINTER(Image), c.c_uint64, Read, c.c_void_p]
    loader.qcom_mdt_metadata_size.argtypes = [c.POINTER(Image)]
    loader.qcom_mdt_metadata_size.restype = c.c_uint64
    loader.qcom_mdt_metadata.argtypes = [c.POINTER(Image), Read, c.c_void_p,
                                         c.c_void_p, c.c_uint64]
    loader.qcom_mdt_span.argtypes = [c.POINTER(Image)]
    loader.qcom_mdt_span.restype = c.c_uint64
    loader.qcom_mdt_place.argtypes = [c.POINTER(Image), c.c_uint, c.c_uint64, c.c_uint64,
                                     c.POINTER(c.c_uint64)]
    return loader


def check(condition, message):
    if not condition:
        raise ValueError(message)


def inspect(loader, path):
    with path.open("rb") as stream:
        image = Fat16Image(stream)
        entries = image.firmware_entries()
        mdt = bytes(image.read_chain(*entries["modem.mdt"]))
        split = Split()
        rc = loader.qcom_mdt_split(c.byref(split), mdt, len(mdt))
        check(rc == 0 and split.count == 32, f"split headers: rc={rc} count={split.count}")
        headers = struct.unpack_from("<I", mdt, 28)[0]
        entry = struct.unpack_from("<I", mdt, 24)[0]
        check(entry == 0x8BC00000, "entry address differs")
        payloads = {}
        for i in range(split.count):
            piece = split.piece[i]
            if not piece.size:
                continue
            name = f"modem.b{i:02}"
            if i == 0:
                payload = mdt[:piece.size]
            elif name in entries:
                payload = bytes(image.read_chain(*entries[name]))
            else:
                payload = mdt[piece.offset:piece.offset + piece.size]
            check(len(payload) == piece.size, f"piece {i} size mismatch")
            from_header = struct.unpack_from("<8I", mdt, headers + 32 * i)
            check((piece.offset, piece.size) == (from_header[1], from_header[4]),
                  f"piece {i} disagrees with ELF")
            payloads[i] = payload

    @PieceRead
    def read_piece(_, n, offset, destination, length):
        payload = payloads.get(n)
        if payload is None or offset + length > len(payload):
            return -1
        c.memmove(destination, payload[offset:offset + length], length)
        return 0

    @Read
    def read_joined(_, offset, destination, length):
        return loader.qcom_mdt_split_read(c.byref(split), read_piece, None, offset,
                                          destination, length)

    parsed = Image()
    check(loader.qcom_mdt_parse(c.byref(parsed), split.size, read_joined, None) == 0,
          "joined MDT rejected")
    check((parsed.elf64, parsed.count, parsed.hash, parsed.header_size, parsed.relocatable)
          == (0, 32, 31, 1076, 1), "unexpected loader geometry")
    size = loader.qcom_mdt_metadata_size(c.byref(parsed))
    metadata = c.create_string_buffer(size)
    check(loader.qcom_mdt_metadata(c.byref(parsed), read_joined, None, metadata, size) == 0
          and metadata.raw == mdt and len(payloads[31]) == 4808
          and metadata.raw[1076:] == payloads[31], "PAS metadata differs from stock MDT")
    verify_header = hashlib.sha384(payloads[0]).digest()
    check(verify_header == payloads[31][288:336], "signed header digest mismatch")

    base, region = 0x8BC00000, 0x13200000
    check(loader.qcom_mdt_span(c.byref(parsed)) == region
          and (parsed.min_address, parsed.max_address) == (base, base + region),
          "loader span differs from Thor MPSS")
    checked, filled, zeroed = 0, 0, 0
    placements = []
    for i in range(parsed.count):
        segment = parsed.segment[i]
        if not segment.load:
            continue
        offset = c.c_uint64()
        rc = loader.qcom_mdt_place(c.byref(parsed), i, base, region, c.byref(offset))
        check(rc == 0 and offset.value == segment.address - base,
              f"segment {i} fails placement")
        placements.append((offset.value, offset.value + segment.memory_size, i))
        zeroed += segment.memory_size - segment.file_size
        if segment.file_size:
            content = c.create_string_buffer(segment.file_size)
            rc = read_joined(None, segment.file_offset, content, segment.file_size)
            digest = hashlib.sha384(content.raw).digest()
            check(rc == 0 and content.raw == payloads[i]
                  and digest == payloads[31][288 + 48*i:336 + 48*i],
                  f"segment {i} differs from signed digest or actual FAT bytes")
            filled += segment.file_size
            checked += 1
    placements.sort()
    check(all(left[1] <= right[0] for left, right in zip(placements, placements[1:])),
          "physical MDT segment overlap")
    rc = loader.qcom_mdt_place(c.byref(parsed), placements[-1][2], base, region-4096,
                               c.byref(c.c_uint64()))
    check(rc == -7, "oversized segment accepted")
    check(len(placements) == 30 and checked == 27 and filled == 109060028,
          "unexpected number of loadable and authenticated-hash fragments")
    print(f"{path.name}: exact C loader accepted 32 ELF32 headers, {len(placements)} disjoint "
          f"load ranges, {checked} contents; {filled} read bytes and {zeroed} BSS bytes; "
          f"MPSS span={region:#x}, joined image={split.size}, PAS metadata={size}; "
          "slot SHA-384 table/header match; 4 KiB-short carveout rejected")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    loader = configure(args.library.resolve())
    for image in args.images:
        inspect(loader, image)


if __name__ == "__main__":
    main()
