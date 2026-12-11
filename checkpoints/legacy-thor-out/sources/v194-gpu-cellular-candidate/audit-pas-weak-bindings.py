from pathlib import Path
import re
import struct

def targets_in_object(assembly,symbols):
    start=int(re.search(r'^([0-9a-f]+) <[^>]+>:',assembly,re.M)[1],16)
    out={}
    for sym in symbols:
        m=re.search(r'\s*([0-9a-f]+):\s+ARM64_RELOC_GOT_LOAD_PAGE21\s+'+re.escape(sym)+r'$',assembly,re.M)
        n=re.search(r'\s*([0-9a-f]+):\s+ARM64_RELOC_GOT_LOAD_PAGEOFF12\s+'+re.escape(sym)+r'$',assembly,re.M)
        if not m or not n:raise ValueError(f'Missing original weak presence relocation for {sym}')
        pair=(int(m[1],16)-start,int(n[1],16)-start)
        if pair[1]!=pair[0]+4:raise ValueError(f'Unexpected relocation pairing for {sym}')
        out[sym]=pair
    return out

def verify_bindings(path,worker,ranges,exports):
    with path.open('rb') as f:
        header=f.read(32)
        if struct.unpack_from('<I',header)[0]!=0xfeedfacf:raise ValueError(path)
        ncmds=struct.unpack_from('<I',header,16)[0]
        segments=[]
        pos=32
        for _ in range(ncmds):
            f.seek(pos)
            cmd,size=struct.unpack('<II',f.read(8))
            if cmd==0x19:
                data=f.read(48)
                va,_,offset,length=struct.unpack_from('<QQQQ',data,16)
                segments.append((va,offset,length))
            pos+=size
        def read(addr,fmt):
            for base,start,span in segments:
                if base<=addr and addr+struct.calcsize(fmt)<=base+span:
                    f.seek(start+addr-base)
                    return struct.unpack(fmt,f.read(struct.calcsize(fmt)))[0]
            raise ValueError(f'{path}: address not in file {addr:#x}')
        def adr_target(addr,w):
            imm=((w>>5)&0x7ffff)<<2|(w>>29)&3
            signed=imm-(1<<21) if imm&(1<<20) else imm
            return (addr & ~4095)+(signed<<12) if w&(1<<31) else addr+signed
        got={}
        for sym,(lo,hi) in ranges.items():
            pc=worker+lo
            a=read(pc,'<I')
            b=read(worker+hi,'<I')
            if a==0xd503201f and (b&0x9f000000)==0x10000000:
                dest=adr_target(pc+4,b)
            elif (a&0x9f000000)==0x10000000 and b==0xd503201f:
                dest=adr_target(pc,a)
            elif a & 0x9f000000==0x90000000 and a & 31==(b>>5)&31:
                page=adr_target(pc,a)
                offset=(b>>10)&0xfff
                if b & 0xffc00000==0xf9400000:
                    dest=read(page+offset*8,'<Q')
                elif b&0xffc00000==0x91000000:
                    dest=page+offset
                else:raise ValueError(f'{sym}: unrecognized linked load {b:#x}')
            else:raise ValueError(f'{sym}: unrecognized linked instructions {a:#x}/{b:#x}')
            if dest!=exports[sym]:
                raise ValueError(f'{path}: weak import gate {sym} materializes {dest:#x}, expected {exports[sym]:#x}')
            got[sym]=hex(dest)
    return got
