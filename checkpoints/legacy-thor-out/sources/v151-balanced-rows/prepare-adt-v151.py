from pathlib import Path
import struct
import sys

thor_out = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(thor_out.parent / "UniXNU-pong/scripts"))
from pong_adt_contract import parse_adt

path = Path(sys.argv[1])
blob = path.read_bytes()
before = parse_adt(blob)
name = "thor-native-scanout"
if name in before["/chosen"]:
    raise ValueError("Scanout property already exists")

def emit(nodes, path):
    entries = nodes[path]
    children = [key for key in nodes if key != "/" and key.rsplit("/", 1)[0] == path.rstrip("/")]
    result = bytearray(struct.pack("<II", len(entries), len(children)))
    for key, value in entries.items():
        result += struct.pack("<32sI", key.encode("ascii"), len(value))
        result += value
        result += bytes(-len(value) % 4)
    for child in children:
        result += emit(nodes, child)
    return result

if emit(before, "/") != blob:
    raise ValueError("Cannot reproduce original ADT encoding")
before["/chosen"][name] = bytes(16)
packed = emit(before, "/")
if parse_adt(packed) != before:
    raise ValueError("Scanout property failed ADT round-trip")
path.write_bytes(packed)
