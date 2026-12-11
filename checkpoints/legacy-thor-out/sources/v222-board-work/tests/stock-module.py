from hashlib import sha256
from pathlib import Path
import struct,subprocess,re
root=Path(__file__).resolve().parents[1]
mod=root.parent/'v221-intake/recovery-cnss2.ko'
raw=mod.read_bytes()
assert sha256(raw).hexdigest()=='f2fe7f48a7fc3d6ab2324422f296051123dbdbd2357b41963baa237f502b6ddf'
elf=struct.unpack_from('<16sHHIQQQIHHHHHH',raw)
hdr=[struct.unpack_from('<IIQQQQIIQQ',raw,elf[6]+i*elf[11]) for i in range(elf[12])]
strings=hdr[elf[13]];names=raw[strings[4]:strings[4]+strings[5]]
ro=next(seg for seg in hdr if names[seg[0]:].split(b'\0',1)[0]==b'.rodata')
data=raw[ro[4]:ro[4]+ro[5]]
args=['/opt/homebrew/opt/llvm/bin/llvm-objdump','-dr','--no-show-raw-insn','--disassemble-symbols=cnss_wlfw_bdf_dnld_send_sync',str(mod)]
asm=subprocess.check_output(args,text=True)
ops={};reloc={}
for line in asm.splitlines():
    m=re.match(r'\s*([0-9a-f]+):\s+(\S+)\s+(.*?)\s*$',line)
    if not m:continue
    addr,op,args=int(m[1],16),m[2],m[3]
    if op=='R_AARCH64_ADD_ABS_LO12_NC' and args.startswith('.rodata+'):
        off=int(args[8:],16)
        reloc[addr]=data[off:].split(b'\0',1)[0]
    elif not op.startswith('R_AARCH64'):
        ops[addr]=op+' '+args.split(' <')[0].split('  //')[0].strip()
for addr,op in {
    0x22688:'ldr w3, [x19, #0x5d8]',0x2268c:'cmp w3, #0xff',0x22690:'b.ne 0x22734',
    0x22694:'ldrb w9, [x19, #0x5d0]',0x22698:'and w8, w0, #0xfffffffe',0x2269c:'cmp w8, #0x6',
    0x226a0:'tbnz w9, #0x4, 0x22784',0x226a4:'b.ne 0x22810',0x22784:'b.ne 0x22870',
    0x22734:'cmp w3, #0xfe',0x22738:'b.hi 0x227b8',0x2273c:'ldrb w8, [x19, #0x5d0]',
    0x22740:'tbnz w8, #0x4, 0x22858',0x227bc:'ubfx w8, w3, #8, #8',0x227c0:'and w4, w3, #0xff',
}.items():assert ops[addr]==op,(hex(addr),ops[addr],op)
for addr,value in {0x226ac:'bd_l1.elf',0x2278c:'bd_l1gf.elf',0x22748:'bdwlan.e%02x',0x2285c:'bdwlang.e%02x',0x227c4:'bdwlan%02x.e%02x',0x226c8:'regdb_xiaomi.bin'}.items():
    assert reloc[addr]==value.encode(),(hex(addr),reloc[addr],value)
    print(f'{addr:08x}',value)
print('Exact stock module branch comparisons, chip flags, device-model predicate and each selected relocation match.')
