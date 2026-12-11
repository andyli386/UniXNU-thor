from pathlib import Path
import re
import runpy
import subprocess

out=Path(__file__).resolve().parent
def output(*args):
    return subprocess.check_output(args,text=True)
def dump(path, symbol, relocs=False):
    return output('xcrun','llvm-objdump','-dr' if relocs else '-d','--disassemble-symbols='+symbol,str(path))
def instructions(asm):
    return [(int(addr,16),int(word,16),op) for addr,word,op in
            re.findall(r'^\s*([\da-f]+):\s+([\da-f]{8})\s+(\w+)\b',asm,re.M)]
def has_call(asm, symbol):
    return bool(re.search(r'\b(?:bl|b)\s+[^\n]*<'+re.escape(symbol)+r'>',asm))
def thread_entry_materialized(asm, target):
    # Darwin arm64 uses x0 for the worker pointer at kernel_thread_start.
    # The linker may relax an ADRP/ADD to ADR/NOP, so decode both forms.
    code=instructions(asm)
    call=re.search(r'^\s*([a-f0-9]+):[^\n]*\bbl\s+[^\n]*<_kernel_thread_start>',asm,re.M)
    if not call:return False
    pc=int(call[1],16)
    address=None
    for addr,w,op in code:
        if not pc-24<=addr<pc:continue
        if (w & 0x1f)==0 and (w & 0x1f000000)==0x10000000:
            imm=((w>>5)&0x7ffff)<<2 | (w>>29)&3
            signed=imm-(1<<21) if imm & (1<<20) else imm
            address=((addr&~4095)+(signed<<12)) if w&(1<<31) else addr+signed
        elif (w&0xffc003ff)==0x91000000 and address is not None:
            address+=((w>>10)&4095)
    return address==target
def strong_exports(path):
    result={}
    for addr,name in re.findall(r'^([a-fA-F0-9]+) \(__TEXT_EXEC,__text\) external (\S+)$',output('/usr/bin/nm','-m',str(path)),re.M):
        result[name]=int(addr,16)
    return result
meta='_pong_thor_mss_after_metadata'
ack='__ZN12_GLOBAL__N_125thorModemRequestLoadStateE20ThorAossPrerequisite'
ready='_pong_thor_pas4_resources_ready'
worker='__ZN12_GLOBAL__N_19pasWorkerEPvi'
stage='__ZN8ThorPas4L10stageImageIPFbjNS_4ArgsEEZN12_GLOBAL__N_19pasWorkerEPviE3$_0EENS_5StageEyyyT_T0_'
spi='_armcpu_spi_attach'
loadfw='_pong_thor_modem_load_firmware'
armobj=out/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/osfmk/DEVELOPMENT/arm_init.o'
power=out/'build-tree/build/pong-power/PongPlatformResources.o'
kernels=[out/'kernel'/filename for filename in ('mach.development.pong','kernel-ipados18-thor.macho')]
edges=[(meta,ack),(worker,spi),(worker,stage),(stage,loadfw)]
for caller,callee in edges:
    if not re.search(r'ARM64_RELOC_BRANCH26\s+'+re.escape(callee)+r'\s*$',dump(power,caller,True),re.M):
        raise ValueError(f'Missing compiled relocation: {caller} -> {callee}')
retired=['_pong_ramoops_console_write','_pong_ramoops_diagnostic_write']
for path in [armobj]+kernels:
    for symbol in retired:
        code=instructions(dump(path,symbol))
        if not code or code[0][1]!=0xd65f03c0 or any(op!='nop' for _,_,op in code[1:]):
            raise ValueError(f'Unleased ramoops write entry {symbol} is not an unconditional return in {path}')
    # arm_init object owns the old recorder initializer. The final kernel must not reference it either.
    if re.search(r'\s_pong_ramoops_console_init$',output('/usr/bin/nm',str(path)),re.M):
        raise ValueError(f'Unexpected unleased recorder initializer in {path}')
binder=runpy.run_path(str(out/'audit-pas-weak-bindings.py'))
weak_symbols=(spi,loadfw,'_thor_modem_dma_lease')
ranges=binder['targets_in_object'](dump(power,worker,True),weak_symbols)
checks={}
for path in kernels:
    exports=strong_exports(path)
    if not {ready,spi,loadfw}<=exports.keys():
        raise ValueError(f'Missing linked strong text definition in {path}: '+str({ready,spi,loadfw}-exports.keys()))
    assembly={s:dump(path,s) for s in {ready,ack,worker,stage,meta}}
    for caller,callee in edges:
        if not has_call(assembly[caller],callee):
            raise ValueError(f'Missing linked branch {caller} -> {callee} in {path}')
    m=re.search(r'^([\da-f]+) <'+re.escape(worker)+r'>:',assembly[worker],re.M)
    if not m:raise ValueError(f'Could not find linked PAS worker in {path}')
    worker_addr=int(m[1],16)
    for entry in (ack,ready):
        if not thread_entry_materialized(assembly[entry],worker_addr):
            raise ValueError(f'Actual thread_start argument in {entry} does not resolve to PAS worker in {path}')
    bound=binder['verify_bindings'](path,worker_addr,ranges,exports)
    checks[path.name]={'strong_text':{sym:hex(exports[sym]) for sym in (ready,spi,loadfw)},
        'nonzero_weak_import_bindings':bound,'pas_worker':hex(worker_addr),'worker_reachable_from':['metadata_then_aop_ack','resources_ready'],
        'spi_and_firmware_loader_branches':True,'ramoops_write_entrypoints_ret':retired}
print('Verified linked strong providers, PAS worker entry pointer and actual worker call path in both final kernels.')
