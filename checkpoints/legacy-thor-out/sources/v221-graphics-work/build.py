from pathlib import Path
import hashlib,json,subprocess,os,struct
p=Path(__file__).resolve().parent;o=p.parent
base=o/'v206-metal-analysis/candidate';release=o/'v214-unified/prepare/metal';ref=json.loads((o/'v209-metal-shadows/candidate-receipt.json').read_bytes())
commands=json.loads((base/'commands.json').read_bytes())['compile']
def run(a): return subprocess.run(list(map(str,a)),check=True,capture_output=True,text=True).stdout
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def sec(path):
    b=path.read_bytes();n=struct.unpack_from('<I',b,16)[0];off=32;result={}
    for i in range(n):
        kind,size=struct.unpack_from('<II',b,off)
        if kind==25:
            ns=struct.unpack_from('<I',b,off+64)[0]
            for j in range(ns):
                k=off+72+80*j
                nm=b[k:k+16].rstrip(b'\0').decode();sg=b[k+16:k+32].rstrip(b'\0').decode()
                _,sz,raw=struct.unpack_from('<QQI',b,k+32)
                if raw and (sg=='__TEXT' or nm=='__objc_methlist'):result[(sg,nm)]=hashlib.sha256(b[raw:raw+sz]).hexdigest()
        off+=size
    return result
sdk=run(['xcrun','--sdk','iphoneos','--show-sdk-path']).strip()
def compile_obj(src,obj):
    args=[v.replace(str(base/'NativeBridgeMetalFrontend.mm'),str(src)).replace(str(base/'PongMetalFrontend.o'),str(obj)) for v in commands]
    args[args.index('-isysroot')+1]=sdk
    args+=['-I',str(base)]
    (p/(obj.stem+'-compile.json')).write_text(json.dumps(args,indent=2)+'\n')
    run(args)
def link(obj,out):
    args=[v.replace(str(base/'PongMetalFrontend.o'),str(obj)) for v in ref['link']]
    args[args.index('-isysroot')+1]=sdk;args[-1]=str(out)
    run(args);run(['codesign','--force','--sign','-','--pagesize','4096',out]);run(['codesign','--verify','--strict',out]);run(['xcrun','dyld_info','-validate_only',out])
    return args
src=release/'NativeBridgeMetalFrontend.mm';candidate=p/src.name
compile_obj(src,p/'control.o');compile_obj(candidate,p/'candidate.o')
assert sec(release/'candidate.o')==sec(p/'control.o')
active=o/'v220-unified/runtime/PongMetalBridge.dylib'
assert sha(active)==sha(release/'PongMetalBridge.dylib')
link(p/'control.o',p/'control.dylib');args=link(p/'candidate.o',p/'PongMetalBridge.dylib')
controlSections,actual=sec(p/'control.dylib'),sec(active)
assert controlSections.keys()==actual.keys() and all(controlSections[k]==actual[k] for k in actual if k not in [('__TEXT','__stubs'),('__TEXT','__objc_stubs')])
dll=p/'PongMetalBridge.dylib'
for flag in ['-gUj','-guj']:assert sorted(run(['xcrun','nm',flag,dll]).splitlines())==sorted(run(['xcrun','nm',flag,active]).splitlines())
assert run(['xcrun','otool','-L',dll]).splitlines()[1:]==run(['xcrun','otool','-L',active]).splitlines()[1:]
assert sec(dll)[('__TEXT','__text')]!=actual[('__TEXT','__text')]
result=dict(active_sha256=sha(active),active_uuid=run(['xcrun','dwarfdump','--uuid',active]).split()[1],control_text_constants_match=True,source=sha(src),candidate_source=sha(candidate),candidate_object=sha(p/'candidate.o'),signed_bridge=sha(dll),candidate_uuid=run(['xcrun','dwarfdump','--uuid',dll]).split()[1],architecture=run(['lipo','-archs',dll]).strip(),same_import_export_names=True,unchanged_dylibs=True,link_args=args)
(p/'build.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='link_args'},indent=2))
