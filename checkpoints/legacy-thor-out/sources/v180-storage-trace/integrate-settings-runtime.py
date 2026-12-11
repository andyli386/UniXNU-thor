from pathlib import Path
import hashlib,json,re,shutil,struct,subprocess,sys

out=Path.cwd()
stage=out.parent/'v180-settings-runtime'
expected=sys.argv[1]
if not re.fullmatch('[a-f0-9]{64}',expected):
    raise SystemExit('Expected signed helper SHA-256')
helper=stage/'runtime/libpong-settings-v180.dylib'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
payload=helper.read_bytes()
if hashlib.sha256(payload).hexdigest()!=expected:
    raise SystemExit('Unexpected final Settings runtime')
if not 32<=len(payload)<=128*1024 or struct.unpack_from('<IIII',payload)[:2]!=(0xfeedfacf,0x0100000c):
    raise SystemExit('Unexpected helper size or architecture')
if struct.unpack_from('<IIII',payload)[3]!=6:
    raise SystemExit('Expected MH_DYLIB helper')
for marker in (b'Pong Settings: Trace ',b'STStorageController',b'STStorageDataInterface',b'storageInfoDict_Remote'):
    if marker not in payload: raise SystemExit('Missing Settings helper marker '+repr(marker))
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(helper)],check=True)
target=out/'runtime/libpong-settings-v180.dylib'
shutil.copy2(helper,target)
if sha(target)!=expected: raise SystemExit('Settings runtime copy mismatch')
baseline=out.parent/'v179-about-trace/runtime'
checks={}
for name in ('libpong-ui.dylib','PongMetalBridge.dylib','libvulkan_freedreno.dylib','ui-tag.txt'):
    actual=out/'runtime'/name
    if actual.read_bytes()!=(baseline/name).read_bytes():
        raise SystemExit('Unexpected retained runtime source '+name)
    checks[name]=sha(actual)
checks[target.name]=expected
source=out/'v180-patches/settings-runtime'
source.mkdir(exist_ok=True)
for name in ('settings_trace18.c','build-settings-trace.sh','settings-trace-test.c','settings-trace-test.log'):
    shutil.copy2(stage/name,source/name)
checks['settings_source_sha256']=sha(source/'settings_trace18.c')
metadata=stage/'verified-runtime.json'
if metadata.exists(): shutil.copy2(metadata,source/metadata.name)
(out/'v180-patches/runtime.json').write_text(json.dumps(checks,indent=2)+'\n')
(out/'runtime/verified.ready').touch()
print('Integrated final signed Settings helper',expected,len(payload))
