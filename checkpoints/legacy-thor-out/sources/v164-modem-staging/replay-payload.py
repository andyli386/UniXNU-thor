from contextlib import ExitStack
import ctypes as c
from pathlib import Path
import re
import sys
tool = c.CDLL(str(Path(__file__).with_name('replay-payload.dylib').resolve()))
Read = c.CFUNCTYPE(c.c_bool, c.c_void_p, c.c_uint64, c.c_void_p, c.c_uint32)
tool.replayPayload.argtypes = [Read, c.c_void_p, c.c_uint, c.POINTER(c.c_uint64)]
tool.replayPayload.restype = c.c_char_p

def replay(source, slot, corrupt_at=0):
    offsets = set()
    simulated_mirror = set()
    new_payload_offset = c.c_uint64(0)
    @Read
    def read(_, offset, dest, size):
        assert 0 < size <= 4096 and offset + size <= 398458880
        source.seek(offset)
        data = source.read(size)
        if len(data) != size:
            return False
        offsets.update(range(offset//4096,(offset+size-1)//4096+1))
        # The sparse stock fixture was captured by the independent FAT reader
        # which only sampled the primary FAT. Reconstruct untouched mirror
        # bytes from that exact primary table for this replay.
        if 13*4096 <= offset and offset+size <= 25*4096 and not any(data):
            source.seek(offset-12*4096)
            data = source.read(size)
            simulated_mirror.add(offset//4096)
        if corrupt_at and offset <= corrupt_at < offset+size:
            data = bytearray(data)
            data[corrupt_at-offset] ^= 1
            data = bytes(data)
        c.memmove(dest, data, size)
        return True
    receipt = tool.replayPayload(read, None, slot, c.byref(new_payload_offset)).decode().strip()
    print(f"reconstructed FAT mirror sectors={sorted(simulated_mirror)}",flush=True)
    return receipt,len(offsets),new_payload_offset.value

with ExitStack() as stack:
    for slot,name in enumerate(sys.argv[1:]):
        f = stack.enter_context(open(name,'rb'))
        receipt,blocks,start = replay(f,slot)
        print(receipt, f'host-replay-unique-blocks={blocks}', flush=True)
        if 'state=sample-verified pieces=3 bytes=26924 piece-mask=0x24000002' not in receipt or not start or blocks > 48:
            raise SystemExit('unexpected stock sample result')
        receipt,blocks,_ = replay(f,slot,start)
        print('First byte modified on host:',receipt,flush=True)
        assert 'state=sample-digest-mismatch pieces=0' in receipt
