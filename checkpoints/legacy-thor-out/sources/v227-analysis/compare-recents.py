from pathlib import Path
import ctypes, hashlib, json, re
w=Path(__file__).resolve().parent
o=w.parent
decode=ctypes.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
decode.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_int]
decode.restype=ctypes.c_size_t
for version in (225,226):
    cap=sorted(o.glob(f'recovery-v{version}-history-*'))[-1]
    p=cap/'Data/mobile/Library/SpringBoard/RecentAppLayouts.pb.lzfse'
    if not p.exists():print(version,"absent");continue
    raw=p.read_bytes();print(version,len(raw),hashlib.sha256(raw).hexdigest(),repr(raw[:36]))
    b=ctypes.create_string_buffer(2**20)
    for off in [0,4,8,16]:
        n=decode(b,len(b),raw[off:],len(raw)-off,None,0x801)
        if n:
            body=b.raw[:n];print("bundle suffixes:", [i.decode() for i in re.findall(rb'com\.apple\.[A-Za-z0-9_\.-]+',body)][:130]);break
    f=json.loads((cap/'app-trace-index.json').read_text());target=(next(cap.glob(f'v{version}-*')).name[5 if version<100 else 5:]).upper()
    print("files by stream", [(k,len(v),sum(target in a.get('matching_uuids',[]) for a in v))for k,v in f.items()])
