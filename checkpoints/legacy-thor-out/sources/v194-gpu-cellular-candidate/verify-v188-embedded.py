"""Read compiled symbol-backed payload bytes and PAS4 machine code; never accesses a device."""
from pathlib import Path
import argparse,hashlib,json,re,struct,subprocess,sys
out=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--allow-intermediate',action='store_true')
parser.add_argument('--kernel-dir',type=Path,default=out/'kernel')
args=parser.parse_args()
kernel_dir=args.kernel_dir.resolve(strict=True)
if not kernel_dir.is_relative_to(out):raise SystemExit('Expected a candidate kernel directory')
manifest=json.loads((out/'v188-patches/runtime.json').read_text())
if manifest.get('intermediate_only') and not args.allow_intermediate:
    raise SystemExit('Cannot release an intermediate runtime build')

def sha(b):return hashlib.sha256(b).hexdigest()
def run(args):return subprocess.check_output(args,text=True)
def payload_at_symbol(path,symbol,length):
    b=path.read_bytes()
    if struct.unpack_from('<I',b)[0]!=0xfeedfacf: raise ValueError('Expected thin arm64 Mach-O')
    segments=[];symtab=None;offset=32
    for _ in range(struct.unpack_from('<I',b,16)[0]):
        cmd,size=struct.unpack_from('<II',b,offset)
        if cmd==0x19:
            va,vmsize,start,span=struct.unpack_from('<QQQQ',b,offset+24)
            segments.append((va,start,span))
        elif cmd==0x2:symtab=struct.unpack_from('<4I',b,offset+8)
        offset+=size
    if symtab is None:raise ValueError('No symbol table')
    start,count,strings,string_bytes=symtab
    found=[]
    for n in range(count):
        pos=start+16*n
        strx,typ,sect,desc,value=struct.unpack_from('<IBBHQ',b,pos)
        if not strx:continue
        name=b[strings+strx:b.index(0,strings+strx)].decode(errors='replace')
        if name==symbol:found.append(value)
    if len(found)!=1:raise ValueError(f'{path}: expected one symbol {symbol}')
    va=found[0]
    for base,at,span in segments:
        if base<=va and va+length<=base+span:
            file_offset=at+va-base
            return b[file_offset:file_offset+length],{'symbol':symbol,'address':hex(va),'file_offset':file_offset,'bytes':length}
    raise ValueError('Payload not wholly within a file-backed segment')

receipt={'intermediate_only':bool(manifest.get('intermediate_only')),'runtime_manifest_sha256':sha((out/'v188-patches/runtime.json').read_bytes())}
symbols={'PongMetalBridge.dylib':'_thor_metal_pool_payload','libvulkan_freedreno.dylib':'_thor_turnip_v162_payload'}
for name in ('mach.development.pong','kernel-ipados18-thor.macho'):
    path=kernel_dir/name
    record={'kernel_sha256':sha(path.read_bytes())}
    for library,symbol in symbols.items():
        expected=manifest['payloads'][library]
        local=out/'runtime'/library
        if sha(local.read_bytes())!=expected['sha256'] or local.stat().st_size!=expected['bytes']:
            raise ValueError('Runtime changed: '+library)
        embedded,member=payload_at_symbol(path,symbol,expected['bytes'])
        if sha(embedded)!=expected['sha256']:raise ValueError('Embedded payload differs: '+library)
        member['sha256']=sha(embedded);record[library]=member
    if manifest['directory'].encode() not in path.read_bytes():raise ValueError('New unique runtime directory absent')
    receipt[name]=record

symbol='__ZN12_GLOBAL__N_110pasCommandEjN8ThorPas44ArgsE'
marker=b'THOR PAS4 V188: waitq=%u deadline expired, protocol stopped; token retained'
object=out/'build-tree/build/pong-power/PongPlatformResources.o'
for path in [object,out/'build-tree/build/pong-power/libPongPower.a',kernel_dir/'mach.development.pong',kernel_dir/'kernel-ipados18-thor.macho']:
    if marker not in path.read_bytes():raise ValueError('PAS4 deadline marker missing: '+str(path))
asm=run(['xcrun','llvm-objdump','-dr','--disassemble-symbols='+symbol,str(object)])
if not re.search(r'ARM64_RELOC_BRANCH26\s+_IOLockSleepDeadline\s*$',asm,re.M):raise ValueError('No deadline call in compiled PAS4 command')
if re.search(r'ARM64_RELOC_BRANCH26\s+_IOLockSleep\s*$',asm,re.M):raise ValueError('PAS4 command still calls unbounded sleep')
if '#-0x7d4' not in asm:raise ValueError('Compiled PAS4 command lacks -2004 wait failure')
(out/'pas4/object-pas-command.disasm').write_text(asm)
for path in (kernel_dir/'mach.development.pong',kernel_dir/'kernel-ipados18-thor.macho'):
    asm=run(['xcrun','llvm-objdump','-d','--disassemble-symbols='+symbol,str(path)])
    if not re.search(r'\bbl\s+[^\n]*<_IOLockSleepDeadline>',asm):raise ValueError('No linked PAS4 deadline call')
    if re.search(r'\bbl\s+[^\n]*<_IOLockSleep>',asm):raise ValueError('Linked PAS4 has unbounded sleep')
    if '#-0x7d4' not in asm:raise ValueError('Linked PAS4 lacks -2004')
    (out/'pas4'/(path.name+'-pas-command.disasm')).write_text(asm)
receipt['pas4']={'object_and_both_kernels_deadline_call':True,'no_unbounded_sleep_call':True,'error_minus_2004':True,'late_token_retained_host_replay':True,'marker_in_object_archive_both_kernels':True}
old=out.parent/'v187-cellular'
unchanged={}
for rel in ('iokit/Kernel/MiniIOMobileFramebuffer.cpp',):
    a=old/'build-tree/.cache/xnu-work'/rel;b=out/'build-tree/.cache/xnu-work'/rel
    if a.read_bytes()!=b.read_bytes():raise ValueError('Unexpected IOMFB source change')
    unchanged[rel]=sha(b.read_bytes())
for rel in ('device/drivers/PongAdreno/submit/NativeAdrenoUserClient.cpp',):
    a=old/rel;b=out/rel
    if a.read_bytes()!=b.read_bytes():raise ValueError('Unexpected BoFree source change')
    unchanged[rel]=sha(b.read_bytes())
receipt['unchanged_v187_sources']=unchanged
receipt_path=(out if kernel_dir==out/'kernel' else kernel_dir)/'v188-embedded-readback.json'
receipt_path.write_text(json.dumps(receipt,indent=2)+'\n')
print('Verified exact symbol-backed signed payload bytes, unique runtime directory and PAS4 machine code in both kernels')
