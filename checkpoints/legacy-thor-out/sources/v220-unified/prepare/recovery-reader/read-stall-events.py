#!/usr/bin/env python3
"""Read validated Thor journal records from a directory produced by Recovery capture."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import uuid
import zlib

ROLES = ("runningboardd", "SpringBoard", "backboardd")
SLOT_BYTES = 512
SLOT_COUNT = 128
RECOVERY_PATHS = [f"{directory}/ThorStall-{role}.bin"
                  for directory in ("logs", "mobile/Library/Logs") for role in ROLES]

RECOVERY_PATHS += [s.replace("/ThorStall-", "/ThorStall-v220-").replace("/ThorSwipeStack-", "/ThorSwipeStack-v220-") for s in RECOVERY_PATHS]

def read_events(path, role, target_boot=None):
    if path.stat().st_size > SLOT_BYTES * SLOT_COUNT:
        raise ValueError(f"oversized journal: {path}")
    data = path.read_bytes()
    records = []
    invalid = []
    for index in range(len(data) // SLOT_BYTES):
        block = data[index*SLOT_BYTES:(index+1)*SLOT_BYTES]
        if block == bytes(SLOT_BYTES):
            continue
        seq, instance, pid, role_id, length = struct.unpack_from("<QQIBxH", block, 8)
        try:
            boot = str(uuid.UUID(block[32:68].decode("ascii"))).upper()
            if (block[:4] != b"TSJ1" or seq < 1 or (seq-1) % SLOT_COUNT != index or
                    not 0 < instance <= seq or not pid or role_id >= len(ROLES) or
                    ROLES[role_id] != role or not 1 <= length <= 383 or
                    struct.unpack_from("<I", block, 508)[0] != zlib.crc32(block[:508])):
                raise ValueError("invalid framing")
            text = block[68:68+length].decode("utf-8")
            if not text.endswith("\n") or "\n" in text[:-1] or "\x00" in text:
                raise ValueError("invalid event")
        except (UnicodeError, ValueError):
            invalid.append(index)
            continue
        if not target_boot or boot == target_boot:
            records.append({"boot": boot, "role": role, "pid": pid, "instance": instance,
                            "seq": seq, "line": text[:-1], "slot": index})
    return ({"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
             "partial_tail_bytes": len(data) % SLOT_BYTES, "invalid_slots": invalid},
            sorted(records, key=lambda r: r["seq"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Recovery capture directory (contains Data), or Data directory")
    parser.add_argument("--boot", type=uuid.UUID, help="Darwin kern.bootsessionuuid")
    args = parser.parse_args()
    root = args.capture / "Data" if (args.capture / "Data").is_dir() else args.capture
    files, records = {}, []
    for rel in RECOVERY_PATHS:
        path = root / rel
        if not path.is_file():
            continue
        role = path.stem.removeprefix("ThorStall-").removeprefix("v220-")
        files[rel], events = read_events(path, role, str(args.boot).upper() if args.boot else None)
        for event in events:
            event["file"] = rel
            records.append(event)
    print(json.dumps({"files": files, "events": records}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
