"""Inspect Apple's two equivalent _objc_msgSend GOT entries without modifying linker output."""
from pathlib import Path
import re
import struct
import subprocess

def bindings(path):
    data=Path(path).read_bytes()
    sections={}
    cursor=32
    for _ in range(struct.unpack_from("<I",data,16)[0]):
        cmd, length=struct.unpack_from("<II",data,cursor)
        if cmd==0x19:
            for j in range(struct.unpack_from("<I",data,cursor+64)[0]):
                sect,seg,addr,size,offset=struct.unpack_from("<16s16sQQI",data,cursor+72+j*80)
                sections[seg.rstrip(b"\0"),sect.rstrip(b"\0")]=(addr,size,offset)
        cursor+=length
    stubs=sections[b"__TEXT",b"__stubs"]
    objc=sections[b"__TEXT",b"__objc_stubs"]
    got=sections[b"__DATA_CONST",b"__got"]
    listing=subprocess.check_output(["xcrun","otool","-Iv",str(path)],text=True)
    refs=[int(m[1],16) for m in re.finditer(r"(?m)^(0x[0-9a-fA-F]+)\s+\d+\s+_objc_msgSend$",listing)]
    candidates=sorted(x for x in refs if got[0]<=x<got[0]+got[1])
    assert len(candidates)==2 and candidates[1]==candidates[0]+8, candidates
    [regular]=[x for x in refs if stubs[0]<=x<stubs[0]+stubs[1]]

    def target(sec,pc):
        offset=sec[2]+pc-sec[0]
        page,load=struct.unpack_from("<II",data,offset)
        assert page&0x9f00001f==0x90000010 and load&0xffc003ff==0xf9400210
        high=((page>>29)&3)|(((page>>5)&0x7ffff)<<2)
        if high&0x100000:
            high-=0x200000
        return (pc&~4095)+(high<<12)+((load>>10)&0xfff)*8

    direct=target(stubs,regular)
    assert objc[1] and objc[1]%32==0
    selectors={target(objc,pc+8) for pc in range(objc[0],objc[0]+objc[1],32)}
    assert len(selectors)==1 and {direct,*selectors}==set(candidates),(direct,selectors,candidates)
    return direct==candidates[0]
