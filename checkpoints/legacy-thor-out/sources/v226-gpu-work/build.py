"""Replay the shipped frontend and rebuild it with the retained IOSurface backing lookup."""
from pathlib import Path
import difflib, hashlib, json, runpy, shutil, subprocess
w=Path(__file__).resolve().parent
o=w.parent
p=o/'v221-unified/prepare'
relink=runpy.run_path(str(p/'build-metal.py'))['make']
meta=json.loads((p/'metal/selection.json').read_bytes())['objc']
rust=o/'v223-unified/prepare/metal'
archive=rust/'libpong_metal_bridge.a'
shipped=o/'v225-unified/runtime/PongMetalBridge.dylib'
name='NativeBridgeMetalFrontend.mm'
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
assert sha(archive)==json.loads((rust/'selection.json').read_text())['archive_sha256']
original=o/'v221-graphics-work'/name
assert sha(original)==meta['after']
old=original.read_text()
s=old
def swap(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
swap('@property(nonatomic,strong) NBBuffer *buffer;',
     '@property(nonatomic,strong) NBBuffer *buffer;\n- (NBBuffer *)hostSyncBacking;')
swap('- (id<MTLBuffer>)buffer {return _surface?nil:(id<MTLBuffer>)_buffer;}',
     '- (id<MTLBuffer>)buffer {return _surface?nil:(id<MTLBuffer>)_buffer;}\n'
     '// IOSurface textures hide the backing from Metal clients. Both ownership\n'
     '// phases need the retained full import, including row and plane padding.\n'
     '- (NBBuffer *)hostSyncBacking {return _surface && IOSurfaceGetPlaneCount(_surface)>1?nil:_buffer;}')
swap('++depth)addBuffer(texture.buffer);','++depth)addBuffer([texture hostSyncBacking]);')
patch=''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name))
(w/'0001-sync-retained-iosurface-backing.patch').write_text(patch)
results={}
for mode in ('control','candidate'):
    d=w/mode;d.mkdir(exist_ok=True);src=d/name;src.write_text(old if mode=='control' else s)
    obj,dll=relink(d,src,archive,True)
    results[mode]={'source_sha256':sha(src),'object_sha256':sha(obj),'sha256':sha(dll),
      'bytes':dll.stat().st_size,'uuid':subprocess.check_output(['xcrun','dwarfdump','--uuid',dll],text=True).split()[1]}
    if mode=='control':assert sha(obj)==meta['object_sha256'] and dll.read_bytes()==shipped.read_bytes()
    else:assert sha(obj)!=meta['object_sha256'] and dll.read_bytes()!=shipped.read_bytes();shutil.copy2(dll,w/'PongMetalBridge.dylib')
results['archive_sha256']=sha(archive);results['patch_sha256']=sha(w/'0001-sync-retained-iosurface-backing.patch')
(w/'build.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results))
