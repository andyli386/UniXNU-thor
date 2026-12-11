#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
thor=$(cd "$out/.." && pwd)
template="$thor/v126-low-dma/boot-thor-unixnu-v126-low-dma.img"
image="$out/boot-thor-unixnu-v156-switcher-cellular.img"
kernel="$out/kernel/kernel-ipados18-thor.macho"
export PATH=/opt/homebrew/bin:$PATH
python=/opt/homebrew/bin/python3.13
test ! -e "$image"
firmware="$thor/v137-retained-performance/thor-v137.fd"
test -s "$firmware"
stage=$(mktemp -d "$out/pack-v156.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
candidate="$stage/$(basename "$image")"

fat_offset() {
    "$python" - "$1" <<'PY'
import struct
import sys
with open(sys.argv[1], "rb") as image:
    header = image.read(16)
magic, firmware_bytes = struct.unpack_from("<8sI", header)
if magic != b"ANDROID!":
    raise SystemExit("Unexpected boot image format")
print(4096 + ((firmware_bytes + 4095) & ~4095))
PY
}

mcopy -i "$template@@$(fat_offset "$template")" '::/EFI/UniXNU/unixnu.toml' "$stage/unixnu.toml"
inject=$("$python" - "$stage/unixnu.toml" <<'PY'
from pathlib import Path
import sys
import tomllib
config = tomllib.loads(Path(sys.argv[1]).read_text())
entry, = (entry for entry in config['entry'] if entry['type'] == 'xnu')
words = entry['args'].split()
assert "memlog=1" in words and "pong_boot_snapshot=1" not in words
item, = (word for word in words if word.startswith("pong_exec_inject="))
target = ",locationd,"
assert item.count(target) == 1
print(item.replace(target, ","))
PY
)
"$python" "$thor/../UniXNU-pong/scripts/pack-thor-boot.py" \
    --template "$template" --kernel "$kernel" --firmware "$firmware" --volume-layout "$thor/volume-layout.json" \
    --output "$candidate" --menu-title 'Thor v156 Switcher and Cellular' --software-platform-identity \
    --boot-arg "$inject" --boot-arg fb_hz=120 --omit-boot-arg fbscale --boot-arg fb_copy=0

adt='::/EFI/UniXNU/Payloads/kernel.macho.adt'
mcopy -i "$template@@$(fat_offset "$template")" "$adt" "$stage/retained.adt"
"$python" "$thor/v152-amp-clusters/prepare-adt-v152.py" "$stage/retained.adt"
"$python" "$out/prepare-cellular-adt-v156.py" "$stage/retained.adt" "$thor/recovery-v118-20261116.ywbyTBkL/thor-recovery-live.dtb"
mcopy -o -i "$candidate@@$(fat_offset "$candidate")" "$stage/retained.adt" "$adt"
mcopy -i "$candidate@@$(fat_offset "$candidate")" "$adt" "$stage/packed.adt"
cmp "$stage/retained.adt" "$stage/packed.adt"
mcopy -i "$candidate@@$(fat_offset "$candidate")" '::/EFI/UniXNU/unixnu.toml' "$stage/packed.toml"
"$python" - "$stage/packed.toml" <<'PY_ARGS'
from pathlib import Path
import sys
import tomllib
config = tomllib.loads(Path(sys.argv[1]).read_text())
entry, = (entry for entry in config["entry"] if entry["type"] == "xnu")
args = entry["args"]
assert len(args.encode()) <= 1023 and "cpus=8" in args.split()
print(f"Verified boot argument length: {len(args.encode())} bytes")
PY_ARGS
mv "$candidate" "$image"
