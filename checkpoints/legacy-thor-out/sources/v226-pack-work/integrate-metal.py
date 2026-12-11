"""Register the independently replayable signed Metal bridge and isolate its staging pool."""
from pathlib import Path
import json,hashlib,shutil,subprocess
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v226-unified';p=r/'prepare';m=p/'metal';g=o/'v226-gpu-work'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
sel=json.loads((g/'build.json').read_bytes());sel['linker_sha256']=sha(o/'v221-unified/prepare/build-metal.py')
assert sha(g/'0001-sync-retained-iosurface-backing.patch')==sel['patch_sha256'] and sha(g/'PongMetalBridge.dylib')==sel['candidate']['sha256']
assert (g/'final.status').read_text().strip()=='0' and 'ARM64 candidate:' in (g/'verify.log').read_text()
assert sha(o/'v221-graphics-work/NativeBridgeMetalFrontend.mm')==sel['control']['source_sha256']
for src,dest in ((g/'0001-sync-retained-iosurface-backing.patch','bridge.patch'),(g/'PongMetalBridge.dylib','PongMetalBridge.dylib'),(o/'v221-graphics-work/NativeBridgeMetalFrontend.mm','control-source.mm'),(o/'v223-unified/prepare/metal/libpong_metal_bridge.a','libpong_metal_bridge.a')):
    assert not (m/dest).exists()
    subprocess.run(['cp','-cp',str(src),str(m/dest)],check=True)
(m/'selection.json').write_text(json.dumps(sel,indent=2)+'\n')
scope=p/'scope.json';s=json.loads(scope.read_bytes());assert 'metal' not in s
s['metal']={'name':'PongMetalBridge.dylib',**{k:sel['candidate'][k] for k in ('sha256','bytes','uuid')}}
s['changes'].append('Use the internal retained backing of single-plane IOSurface textures for host ownership sync, keeping multi-plane fallback and the public Metal buffer semantics.')
scope.write_text(json.dumps(s,indent=2)+'\n')
subprocess.run(['/opt/homebrew/bin/python3.13','-IB',p/'stage-metal.py','stage'],check=True)
