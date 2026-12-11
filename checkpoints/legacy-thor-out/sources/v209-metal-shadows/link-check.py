"""Link one isolated artifact, verify the exported binary ABI, SDK dependencies and instructions."""
from pathlib import Path
import difflib,hashlib,json,re,shlex,subprocess,sys
here=Path(__file__).resolve().parent
out=here.parent
root=out/'v206-metal-analysis/candidate'
v207=out/'v207-metal-display/runtime/PongMetalBridge.dylib'
base_archive=out/'v194-gpu-cellular-candidate/runtime-build/rust-recovery/target/aarch64-apple-ios/release/libpong_metal_bridge.a'
archive=here/'target/aarch64-apple-ios/release/libpong_metal_bridge.a'
old=json.loads((root/'commands.json').read_text())['link']
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def text(*args):return subprocess.check_output(list(args),text=True)
def inventory(lib):
    nm=text('xcrun','nm','-n',lib)
    start=None
    for line in nm.splitlines():
        s=line.split()
        if len(s)!=3 or s[1] not in ('t','T'):continue
        addr=int(s[0],16)
        if start is not None and addr>start:break
        if re.search('metal2vulkan_runtime6render7shadows12pass_shadowsI',s[2]):
            start=addr
    else:raise RuntimeError('No complete pass_shadows symbol')
    asm=text('xcrun','llvm-objdump','-d','--no-show-raw-insn',f'--start-address={start}',f'--stop-address={addr}',lib)
    assert re.search(r'\b(ret|b)\b',asm)
    exports=sorted(text('xcrun','nm','-gjU',lib).splitlines())
    imports=sorted(text('xcrun','nm','-gju',lib).splitlines())
    libs=[line.strip() for line in text('xcrun','otool','-L',lib).splitlines()[1:]]
    normalized=[s.split(', current version')[0]+')' for s in libs]
    version=text('xcrun','vtool','-show-build',lib).splitlines()[1:]
    return exports,imports,libs,normalized,asm,version,start,addr
mode=sys.argv[1]
assert mode in ('control','candidate')
if mode=='candidate':
    assert json.loads((here/'final-rust-exit.json').read_text())['exit_code']==0
    assert 'semantic_cases=210' in (here/'final-tests.txt').read_text()
    assert (here/'control-receipt.json').exists()
dest=here/(('v207-relinked-control.dylib') if mode=='control' else 'PongMetalBridge.dylib')
arch=base_archive if mode=='control' else archive
assert sha(base_archive)=='f323999ef888753cafece5aa1aba78cb4dc526f3c66762cbc83d3f051a83e7ef'
assert sha(root/'PongMetalFrontend.o')=='05277a9c74ed855748097437b4608c55e6afe7eada7235a0fbf1657ae577ab2e'
assert sha(v207)=='06fa2108f2196e9aea9fb6be1d5c5cbb0635e85b9f7a21fd0a3df8998d27b75d'
if mode=='candidate':assert sha(arch)!=sha(base_archive)
sdk=text('xcrun','--sdk','iphoneos','--show-sdk-path').strip()
cmd=old.copy();cmd[cmd.index('-isysroot')+1]=sdk
idx=next(i for i,s in enumerate(cmd) if s.startswith('-Wl,-force_load,'))
cmd[idx]='-Wl,-force_load,'+str(arch)
cmd[-1]=str(dest)
subprocess.run(cmd,check=True)
subprocess.run(['codesign','-f','-s','-','--pagesize','4096',dest],check=True)
subprocess.run(['codesign','--verify','--strict',dest],check=True)
a=inventory(v207); b=inventory(dest)
assert a[0]==b[0] and len(a[0])==222, sorted(set(a[0])^set(b[0]))
assert a[1]==b[1],sorted(set(a[1])^set(b[1]))
assert a[3]==b[3], (a[3],b[3])
assert any(re.search(r'minos\s+18\.0',l) for l in b[5])
assert any(re.search(r'platform\s+IOS\b',l) for l in b[5])
assert b'native-metal: waitUntilCompleted refused a completed-handler cycle' in dest.read_bytes()
(here/(mode+'-pass-shadows.asm')).write_text(b[4])
(here/'v207-pass-shadows.asm').write_text(a[4])
abi={'exported_names':len(b[0]),'imported_names':len(b[1]),'exports_sha256':hashlib.sha256(('\n'.join(b[0])+'\n').encode()).hexdigest(),'imports_sha256':hashlib.sha256(('\n'.join(b[1])+'\n').encode()).hexdigest(),'dependency_names_and_compat_versions_equal':a[3]==b[3],'v207_dependencies':a[2],'linked_dependencies':b[2]}
record={'mode':mode,'path':str(dest),'sha256':sha(dest),'bytes':dest.stat().st_size,'uuid':text('xcrun','dwarfdump','--uuid',dest).split()[1],'abi':abi,'build_version':b[5],'v207_build_version':a[5],'pass_shadows':{'start':hex(b[6]),'end':hex(b[7]),'bytes':b[7]-b[6],'v207_bytes':a[7]-a[6]},'rust_archive':{'path':str(arch),'sha256':sha(arch)},'objc_object_sha256':sha(root/'PongMetalFrontend.o'),'signing':'ad hoc 4096 codesign --verify --strict PASS','link':cmd}
if mode=='candidate':
    record['production_file']='translator/crates/metal2vulkan-runtime/src/render/shadows.rs'
    record['release_files']={p:sha(here/p) for p in ['0001-index-pass-shadow-identities.patch',record['production_file'],'check-pass-shadows.py','final-tests.txt','threshold-study.txt','final-rust-command.json','final-rust-exit.json','scanout-convert-v187-original.air','source-change-proof.json','control-receipt.json']}
    control=json.loads((here/'control-receipt.json').read_text())
    assert record['uuid']!=control['uuid'] and record['sha256']!=control['sha256']
    assert record['pass_shadows']['bytes']!=control['pass_shadows']['bytes']
    (here/'abi-export-names.txt').write_text('\n'.join(b[0])+'\n')
    (here/'abi-import-names.txt').write_text('\n'.join(b[1])+'\n')
(here/(mode+'-receipt.json')).write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps({k:record[k] for k in ('mode','sha256','uuid','bytes','pass_shadows')}))
