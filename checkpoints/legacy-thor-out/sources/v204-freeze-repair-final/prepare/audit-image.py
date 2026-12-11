"""Verify release by parsing Android v4 and both FAT16 copies directly, independently of mtools."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import tomllib

H = lambda b:hashlib.sha256(b).hexdigest()
U16 = lambda b,o:struct.unpack_from("<H",b,o)[0]
U32 = lambda b,o:struct.unpack_from("<I",b,o)[0]
out = Path(__file__).resolve().parents[1]
parent = out.parent / "v203-display-120hz"
artifact = out / "boot-thor-unixnu-v204-metal-cpu-present.img"
basis = parent / "boot-thor-unixnu-v203-c-metal-cpu-present.img"


def decode(path):
    raw = path.read_bytes()
    assert raw[:8] == b"ANDROID!" and U32(raw,40)==4
    start = 4096 + ((U32(raw,8)+4095)//4096)*4096
    size=U32(raw,12)
    body=memoryview(raw)[start:start+size]
    assert start+size+U32(raw,1580)==len(raw)
    sec=U16(body,11)
    cluster=int(body[13])*sec
    table_start=U16(body,14)*sec
    table_size=U16(body,22)*sec
    copies=body[16]
    assert sec==512 and copies==2
    table=body[table_start:table_start+table_size]
    assert table==body[table_start+table_size:table_start+2*table_size]
    roots=table_start+copies*table_size
    roots_size=((U16(body,17)*32+sec-1)//sec)*sec
    first=roots+roots_size
    members={}
    used=set()
    def content(index):
        chunks=[]
        while index<0xfff8:
            assert 2<=index<0xfff0 and index not in used
            used.add(index)
            off=first+(index-2)*cluster
            assert off+cluster<=len(body)
            chunks.append(body[off:off+cluster])
            index=U16(table,index*2)
        return b"".join(chunks)
    def directory(name, entries):
        long={}
        for ofs in range(0,len(entries),32):
            entry=entries[ofs:ofs+32]
            if not entry[0]:break
            if entry[0]==0xe5:
                long={};continue
            attr=entry[11]
            if attr==0xf:
                order=entry[0]&0x3f
                if entry[0]&0x40:long={}
                long[order]=bytes(entry[1:11])+bytes(entry[14:26])+bytes(entry[28:32])
                continue
            base=bytes(entry[:8]).decode("cp437").rstrip()
            ext=bytes(entry[8:11]).decode("cp437").rstrip()
            short=base+("."+ext if ext else "")
            leaf=(b"".join(long[i] for i in range(1,len(long)+1)).decode("utf-16-le").split("\0",1)[0] if long else short)
            long={}
            if attr&8 or leaf in (".",".."):continue
            key=name+"/"+leaf.casefold()
            cid=U16(entry,26)
            data=content(cid) if cid else b""
            if attr&0x10:directory(key,data)
            else:
                size=U32(entry,28)
                assert size<=len(data) and key not in members
                members[key]=data[:size]
    directory("",body[roots:roots+roots_size])
    front=bytearray(raw[:start]);front[12:16]=bytes(4)
    return members,H(front),H(raw[start+size:]),H(raw)


new,firmware,signature,digest=decode(artifact)
old,old_firmware,old_signature,base_digest=decode(basis)
assert firmware==old_firmware and signature==old_signature
assert base_digest=="3ab5a156868d08b1c2082d03b64f28010ce19af6664bdca3fb48b5bfb0d286af"
assert new.keys()==old.keys()
kernel="/efi/unixnu/payloads/kernel.macho"
menu="/efi/unixnu/unixnu.toml"
manifest="/efi/unixnu/pong-boot-manifest.json"
changed=sorted(k for k in new if new[k]!=old[k])
assert set(changed)=={kernel,menu,manifest}
K=new[kernel]
m=json.loads(new[manifest])
m0=json.loads(old[manifest])
args=next(e["args"] for e in tomllib.loads(new[menu].decode())["entry"] if e["type"]=="xnu")
assert args==m["boot_args"]==m0["boot_args"] and len(args.encode())==1022
receipt=json.loads((out/"runtime/final-inputs.json").read_bytes())
assert H(K)==m["kernel_sha256"]==H((out/"kernel/kernel-ipados18-thor.macho").read_bytes())
assert m["version"]==204 and m["candidate_parent"]==base_digest
assert m["runtime_directory"]==receipt["pool_path"]
for n,v in receipt["payloads"].items():
    p=(out/"runtime"/n).read_bytes()
    assert K.count(p)==1 and H(p)==v["sha256"]
for n in ("PongMetalBridge.dylib","libpong-console-v203.dylib"):
    assert (parent/"runtime"/n).read_bytes() not in K
for name,field in (("PongMetalBridge.dylib","bridge"),("libpong-console-v204.dylib","diagnostic")):
    assert m[field+"_sha256"]==receipt["payloads"][name]["sha256"] and m[field+"_uuid"]==receipt["payloads"][name]["uuid"]
assert b"THOR RPMH V204:" in K and b"THOR CONSOLE V204: %s diagnostic armed" in K
assert digest==json.loads((out/"BUILD-C.json").read_bytes())["image_sha256"]
print(json.dumps(dict(image_sha256=digest,firmware_sha256=firmware,signature_sha256=signature,
                      image_bytes=artifact.stat().st_size,kernel_sha256=H(K),changed_fat_files=changed,
                      argument_bytes=len(args.encode()),bridge_uuid=m["bridge_uuid"],console_uuid=m["diagnostic_uuid"],
                      runtime_directory=m["runtime_directory"]),indent=2))
