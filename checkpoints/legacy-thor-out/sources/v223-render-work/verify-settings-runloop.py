"""Read completed Settings main-runloop hangs from a Thor 22H374 capture and its boot-scoped timeline."""
from pathlib import Path
import argparse
import ctypes
import json
import re
import runpy
import struct
from uuid import UUID

OUT = Path(__file__).resolve().parent.parent
reader = runpy.run_path(str(OUT / 'v204-freeze-repair-final/verify-captured-trial.py'))

def blocks(data, begin=0):
    pos = begin
    while pos + 16 <= len(data):
        tag, _, size = struct.unpack_from('<IIQ', data, pos)
        pos += 16
        if size > len(data) - pos:
            raise ValueError('incomplete unified-log record')
        yield tag, data[pos:pos+size]
        pos += (size+7) & ~7

def process_ids(meta):
    _, offset, count = struct.unpack_from('<3H', meta)
    pid_by_key = {}
    cur = 24 + offset
    for _ in range(count):
        _, _, _, _, a, b, pid, _, _, n, _ = struct.unpack_from('<HHHHQIIIIII', meta, cur)
        cur += 40 + 16*n
        nsub, _ = struct.unpack_from('<II', meta, cur)
        cur += 8 + ((nsub*6+7) & ~7)
        if cur > len(meta):
            raise ValueError('invalid process catalogue')
        pid_by_key[a, b] = pid
    return pid_by_key

def unpack_chunk(data):
    target, = struct.unpack_from('<I', data, 4)
    if target > 64*1024*1024:
        raise ValueError('oversize unified-log chunk')
    if data[:4] == b'bv4-':
        chunk = data[8:8+target]
        if len(chunk) != target:
            raise ValueError('short stored chunk')
        return chunk
    if data[:4] != b'bv41':
        raise ValueError('unsupported unified-log compression')
    size, = struct.unpack_from('<I', data, 8)
    if size > len(data)-12:
        raise ValueError('truncated compressed chunk')
    buf = ctypes.create_string_buffer(target)
    fn = ctypes.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
    fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int]
    fn.restype = ctypes.c_size_t
    if fn(buf,target,data[12:12+size],size,None,0x101) != target:
        raise ValueError('bad decompressed size')
    return buf.raw

def messages(data, threads):
    ids = {}
    for tag, blob in blocks(data):
        if tag == 0x600b:
            ids = process_ids(blob)
        elif tag == 0x600d:
            for kind, block in blocks(unpack_chunk(blob)):
                if kind != 0x6001:
                    continue
                pid = ids.get(struct.unpack_from('<QI', block))
                if pid not in threads:
                    continue
                upto, = struct.unpack_from('<H', block, 16)
                base, = struct.unpack_from('<Q', block, 24)
                off = 32
                end = min(16+upto, len(block))
                while off+24 <= end and block[off]:
                    typ, _, flags, fmt, tid, lo, hi, sz = struct.unpack_from('<BBHIQIHH', block, off)
                    off += 24
                    if off+sz > end:
                        break
                    body = block[off:off+sz]
                    off += sz
                    for _ in range((-sz)&7):
                        if off == end or block[off]:
                            break
                        off += 1
                    if tid in threads[pid]:
                        yield pid, tid, base+lo+(hi<<32), typ, flags, fmt, body

def analyze(capture, release, boot):
    capture = capture.resolve()
    stamp = str(boot).upper()
    if (capture/'capture.status').read_text().strip() != '0':
        raise ValueError('unsuccessful recovery reading')
    manifest = json.loads((capture/'manifest.json').read_bytes())
    if not manifest['verified_zero_writes']:
        raise ValueError('no read-only receipt')
    inventory = json.loads((capture/'console-history.json').read_bytes())
    if stamp not in inventory.get(f'corroborated_v{release}', []):
        raise ValueError('boot and release missing from joint console histories')
    pins = (capture/f'v{release}-{stamp}'/'timeline.tsv').read_text().splitlines()
    threads, pushes = {}, {}
    for line in pins:
        if m := re.search(r'PONG SETTINGS\[(\d+)\]: .* Trace nav185 id=\d+ op=\w+ .*? tid=(\d+) ', line):
            pid, tid = map(int, m.groups())
            threads.setdefault(pid,set()).add(tid)
        if m := re.search(r'PONG SETTINGS\[(\d+)\]: .* nav touch=(\d+) recv_us=\d+ ui_touch_us=\d+ push_us=(\d+)', line):
            pid, touch, tick = map(int,m.groups())
            pushes.setdefault(pid,{})[touch]=tick
    grouped = reader['records_for'](capture)
    for group in manifest['volumes']['Data'].values():
        if isinstance(group,list):
            grouped.update({r['path']:r for r in group if isinstance(r,dict) and r.get('path') and r.get('sha256')})
    durations, ends, scales = {}, {}, set()
    files=0
    for path, record in grouped.items():
        if not path.endswith('.tracev3'):
            continue
        raw = reader['recovered'](capture, record)
        if boot.bytes not in raw[:224]:
            continue
        files += 1
        num, den = struct.unpack_from('<II',raw,16)
        if not num or not den:
            raise ValueError('invalid mach timebase')
        scales.add((num,den))
        for pid,tid,t,typ,flags,fmt,b in messages(raw,threads):
            if (typ,flags,fmt)==(4,516,0x30e926aa) and len(b)==18 and b[8:10]==bytes((0,8)):
                durations[pid,tid,t]=struct.unpack_from('<d',b,10)[0]
            elif (typ,flags,fmt)==(6,33284,0x30e92a0e) and len(b)>=40 and b[20:22]==b[30:32]==bytes((2,8)) and b'com.apple.Preferences\0Completed Runloop Hang\0' in b:
                ends[pid,tid,t]=(struct.unpack_from('<Q',b,22)[0],struct.unpack_from('<Q',b,32)[0])
    if len(scales)>1:
        raise ValueError('conflicting mach timebases')
    result=[]
    if scales:
        num,den=scales.pop()
        us=num/(den*1000)
        for (pid,tid,logged),(begin,end) in sorted(ends.items()):
            length=(end-begin)*us/1000
            pairs=[(p,d) for p,d in durations.items() if p[:2]==(pid,tid) and abs(p[2]-logged)*us<2000 and abs(d*1000-length)<0.1]
            if not 0 < begin < end <= logged or (logged-end)*us>=2000 or len(pairs)!=1:
                continue
            durations.pop(pairs[0][0])
            result.append(dict(pid=pid,tid=tid,begin_us=round(begin*us),end_us=round(end*us),duration_ms=round(length,3),touches=[n for n,tick in pushes.get(pid,{}).items() if begin*us<=tick<=end*us]))
    return dict(boot=stamp,release=release,trace_files=files,nav_main_threads={k:sorted(v) for k,v in threads.items()},hangs=result,unpaired_signposts=len(ends)-len(result),unpaired_duration_logs=len(durations))

if __name__=='__main__':
    options=argparse.ArgumentParser(description=__doc__)
    options.add_argument('capture',type=Path)
    options.add_argument('release',type=int)
    options.add_argument('boot',type=UUID)
    args=options.parse_args()
    print(json.dumps(analyze(args.capture,args.release,args.boot),indent=2))
