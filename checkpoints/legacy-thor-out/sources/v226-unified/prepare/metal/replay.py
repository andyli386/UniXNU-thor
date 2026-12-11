"""Compile and sign both Objective-C++ frontends with the same verified Rust archive and check exact bytes."""
import hashlib,json,runpy,shutil,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
out=next(d for d in here.parents if (d/'v225-unified/package-v225.py').is_file())
p=out/'v221-unified/prepare';b=out/'v225-unified';m=json.loads((here/'selection.json').read_bytes())
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
make=runpy.run_path(str(p/'build-metal.py'))['make']
arc=here/'libpong_metal_bridge.a';base=here/'control-source.mm';patch=here/'bridge.patch'
assert sha(base)==m['control']['source_sha256']==json.loads((p/'metal/selection.json').read_bytes())['objc']['after']
assert sha(patch)==m['patch_sha256']
assert sha(arc)==m['archive_sha256']==json.loads((out/'v223-unified/prepare/metal/selection.json').read_bytes())['archive_sha256']
assert sha(p/'build-metal.py')==m['linker_sha256']
for mode,expected in [('control',b/'runtime/PongMetalBridge.dylib'),('candidate',here/'PongMetalBridge.dylib')]:
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve();src=root/'NativeBridgeMetalFrontend.mm';shutil.copy2(base,src)
        if mode=='candidate':
            subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',patch],cwd=root,check=True)
        assert sha(src)==m[mode]['source_sha256']
        # Match the archived library input name used by the shipping Apple linker when it builds the UUID.
        inherited=out/'v223-unified/prepare/metal/libpong_metal_bridge.a'
        assert sha(inherited)==sha(arc)
        obj,dll=make(root,src,inherited,True)
        assert sha(obj)==m[mode]['object_sha256'],(mode,sha(obj),m[mode]['object_sha256'])
        if sha(dll)!=m[mode]['sha256']:
            raise AssertionError((mode,'signed',sha(dll),m[mode]['sha256'],dll.stat().st_size))
        assert dll.read_bytes()==expected.read_bytes()
        subprocess.run(['codesign','--verify','--strict',dll],check=True)
        assert subprocess.check_output(['xcrun','dwarfdump','--uuid',dll],text=True).split()[1]==m[mode]['uuid']
print('Verified byte-exact signed v225 control and v226 candidate.')
