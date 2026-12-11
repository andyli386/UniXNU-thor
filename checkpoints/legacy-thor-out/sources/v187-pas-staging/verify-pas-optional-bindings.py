"""Resolve the three weak_import entry guards in the final PAS4 worker text."""
import re
import struct
import subprocess
import sys
from pathlib import Path

worker = '__ZN12_GLOBAL__N_19pasWorkerEPvi'
providers = {'_thor_modem_dma_lease', '_armcpu_spi_attach', '_pong_thor_modem_load_firmware'}

def dump_object(path):
    s = subprocess.check_output(['xcrun','llvm-objdump','-dr','--disassemble-symbols='+worker,path],text=True)
    start = int(re.search(r'^([0-9a-f]+) <'+worker+r'>:',s,re.M)[1],16)
    first = {}
    for pc,symbol in re.findall(r'^\s*([0-9a-f]+):\s+ARM64_RELOC_GOT_LOAD_PAGE21\s+(\S+)',s,re.M):
        if symbol in providers: first.setdefault(symbol,int(pc,16)-start)
    assert first.keys()==providers,first
    return first

def vm_reader(data):
    assert struct.unpack_from('<I',data)[0]==0xfeedfacf
    ncmds = struct.unpack_from('<I',data,16)[0]
    off = 32
    segs = []
    for _ in range(ncmds):
        cmd,size = struct.unpack_from('<II',data,off)
        if cmd==0x19:
            addr,_,start,length=struct.unpack_from('<4Q',data,off+24)
            segs.append((addr,start,length))
        off += size
    def read(fmt, addr):
        for va,start,length in segs:
            if 0<=addr-va<=length-struct.calcsize(fmt):
                return struct.unpack_from(fmt,data,start+addr-va)
        raise ValueError(f'unmapped {addr:x}')
    return read

def adr_target(ins,pc):
    assert (ins & 0x1f000000)==0x10000000 and (ins & 31)==8,hex(ins)
    value=((ins>>5)&0x7ffff)*4+((ins>>29)&3)
    if value & 0x100000: value-=0x200000
    return ((pc & ~4095)+(value<<12)) if ins>>31 else pc+value

def check(kernel,offsets):
    syms=subprocess.check_output(['xcrun','nm','-nm',kernel],text=True)
    addrs={}
    for addr,sym in re.findall(r'^([0-9a-f]+) \(__TEXT_EXEC,__text\).* (\S+)$',syms,re.M):
        if sym in providers or sym==worker:addrs[sym]=int(addr,16)
    assert len(addrs)==4,addrs
    read=vm_reader(Path(kernel).read_bytes())
    for name,off in sorted(offsets.items()):
        pc=addrs[worker]+off; a,b=read('<II',pc)
        if a==0xd503201f:
            target=adr_target(b,pc+4);method='nop/adr'
        elif b==0xd503201f:
            target=adr_target(a,pc);method='adr/nop'
        else:
            base=adr_target(a,pc);imm=(b>>10)&4095
            if (b & 0xffc003ff)==0x91000108:target=base+imm;method='adrp/add'
            elif (b & 0xffc003ff)==0xf9400108:
                (target,)=read('<Q',base+imm*8);method='adrp/ldr GOT'
            else:raise ValueError(f'unrecognized second instruction {b:08x} at {pc:x}')
        print(kernel, name, method, f'0x{target:x}', flush=True)
        assert target==addrs[name],(name,hex(target),hex(addrs[name]))

if __name__=='__main__':
    offsets=dump_object(sys.argv[1])
    for kernel in sys.argv[2:]:check(kernel,offsets)
