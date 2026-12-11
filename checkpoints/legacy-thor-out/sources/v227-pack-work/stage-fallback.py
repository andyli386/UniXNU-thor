from pathlib import Path
import json,hashlib,subprocess
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';m=p/'metal';g=o/'v227-metal-work'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert not m.exists()
sel=json.loads((g/'selection.json').read_bytes())
assert sel['candidate']['sha256']==sha(o/'v225-unified/runtime/PongMetalBridge.dylib')=='95aaa62d506e5d4e46c423b1732c869938c545dea394f20bc10d930de85f712d'
assert sel['parent']['sha256']==sha(o/'v226-unified/runtime/PongMetalBridge.dylib')=='9dbb47eb45861e3407a21981f193dbcdfe8d012769947933874f4705080baa71'
assert sha(g/'PongMetalBridge.dylib')==sel['candidate']['sha256']
assert sel['patch_sha256']==sha(g/sel['patch']) and (g/'rebuild.status').read_text().strip()=='0'
m.mkdir()
for src,dst in [(g/'baseline/NativeBridgeMetalFrontend.mm','parent-source.mm'), (g/sel['patch'],'bridge.patch'),(g/'PongMetalBridge.dylib','PongMetalBridge.dylib'),(o/'v223-unified/prepare/metal/libpong_metal_bridge.a','libpong_metal_bridge.a')]:
    subprocess.run(['cp','-cp',str(src),str(m/dst)],check=True)
sel['linker_sha256']=sha(o/'v221-unified/prepare/build-metal.py')
(m/'selection.json').write_text(json.dumps(sel,indent=2)+'\n')
(m/'replay.py').write_text((w/'replay-metal.py').read_text())
scope=p/'scope.json';s=json.loads(scope.read_bytes());assert 'metal' not in s
s['metal']={'name':'PongMetalBridge.dylib','source_release':'v225',**{k:sel['candidate'][k] for k in ('sha256','bytes','uuid')}}
s['changes'].append('Restore the v225 signed Metal bridge, preserving the plane and texture-view fixes. IOSurface aliases retain the full implicit cache maintenance on later submissions.')
scope.write_text(json.dumps(s,indent=2)+'\n')
package=r/'package-v227.py';t=package.read_text()
assert t.count('bridge_version = "v227" if metal else "v226"')==1
package.write_text(t.replace('bridge_version = "v227" if metal else "v226"','bridge_version = metal["source_release"] if metal else "v226"'))
evidence=w/'evidence.json';d=json.loads(evidence.read_bytes());d['metal']={n:'v227-metal-work/'+src for n,src in [('signed-rebuild.log','rebuild.log'),('reuse.log','reuse.log'),('check-reuse.py','check-reuse.py')]};evidence.write_text(json.dumps(d,indent=2)+'\n')
subprocess.run(['/opt/homebrew/bin/python3.13','-IB',p/'stage-metal.py','stage'],check=True)
