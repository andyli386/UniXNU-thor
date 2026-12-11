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
parent = out.parent / "v204-freeze-repair-final"
artifact = out / "boot-thor-unixnu-v204-metal-cpu-present.img"
basis = parent / "boot-thor-unixnu-v204-metal-cpu-present.img"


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


old,firmware,signature,origin=decode(basis)
assert origin=="314143a982e7ec294b360f783328a1ff70d5d3995db0890ebaef743e787226da"
b,_,_,bd=decode(out.parent/'v203-display-120hz/boot-thor-unixnu-v203-b-software-120hz.img')
assert bd=='73ee7d7fb1250205365e850ca74eb5b15cb1f1fe5c0e3de79b7b5dd79880d424'
kf,mf,cf='/efi/unixnu/payloads/kernel.macho','/efi/unixnu/pong-boot-manifest.json','/efi/unixnu/unixnu.toml'
args=lambda boot:next(e['args'] for e in tomllib.loads(boot.decode())['entry'] if e['type']=='xnu')
base_args=args(b[cf])
kernel_hash=H((out/'kernel/kernel-ipados18-thor.macho').read_bytes())
R=json.loads((out/'runtime/final-inputs.json').read_bytes())
results={};common={}
for role,file in (('private','boot-thor-unixnu-v205-software-private-gpu.img'),('control','boot-thor-unixnu-v205-software-gpu-off.img')):
    files,fw,sig,h=decode(out/file);K=files[kf];M=json.loads(files[mf]);A=args(files[cf])
    assert fw==firmware and sig==signature and files.keys()==old.keys()
    assert {k for k in files if old[k]!=files[k]}=={kf,mf,cf}
    assert H(K)==M['kernel_sha256']==kernel_hash and M['version']==205 and M['candidate_parent']==origin
    assert A==M['boot_args']==(base_args+(' pong_adreno_start=1' if role=='private' else ''))
    assert len(A.encode())<=1023 and ('pong_metal=1' not in A and 'pong_gpu_scanout=1' not in A)
    for n,r in R['payloads'].items():
        data=(out/'runtime'/n).read_bytes();assert H(data)==r['sha256'] and K.count(data)==1
    assert R['diagnostic_stage_path']==M['diagnostic_stage_path'] and R['diagnostic_stage_path'].encode()+bytes(1) in K
    assert (parent/'runtime/libpong-console-v204.dylib').read_bytes() not in K
    for token in ('THOR GPU V205: healthy kernel backend','THOR UI V205: software compositor selected','THOR RPMH V204:','THOR APP ROLE V205: at_us=','THOR CONSOLE V205:'):
        assert token.encode() in K
    public=json.loads((out/('BUILD-'+role+'.json')).read_bytes()); assert h==public['image_sha256'] and public['filesystem_check']==0
    results[role]=dict(file=file,sha256=h,size=(out/file).stat().st_size,args_bytes=len(A.encode()),gpu_start=(role=='private'))
    common[role]={k:H(v) for k,v in files.items()}
assert {k for k in common['private'] if common['private'][k]!=common['control'][k]}=={mf,cf}
print(json.dumps(dict(images=results,kernel_sha256=kernel_hash,firmware_sha256=firmware,signature_sha256=signature,
                      console_uuid=R['payloads']['libpong-console-v205.dylib']['uuid'],same_kernel=True,
                      boot_argument_difference='pong_adreno_start=1',source_image_sha256=origin),indent=2))
