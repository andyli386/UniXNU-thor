"""Independently compile the pinned v226 parent and restored v225 Metal against the releasing toolchain and compare entire signed files."""
from pathlib import Path
import hashlib,json,runpy,shutil,subprocess,tempfile
here=Path(__file__).resolve().parent
out=next(d for d in here.parents if (d/'v226-unified/package-v226.py').is_file())
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
m=json.loads((here/'selection.json').read_bytes());link=out/'v221-unified/prepare/build-metal.py'
assert sha(link)==m['linker_sha256']
arc=out/'v223-unified/prepare/metal/libpong_metal_bridge.a'
assert sha(arc)==m['archive_sha256']==sha(here/'libpong_metal_bridge.a')
make=runpy.run_path(str(link))['make'];patch=here/'bridge.patch';assert sha(patch)==m['patch_sha256']
for key,expect in [('parent',out/'v226-unified/runtime/PongMetalBridge.dylib'),('candidate',here/'PongMetalBridge.dylib')]:
    spec=m[key]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);src=root/'NativeBridgeMetalFrontend.mm';shutil.copy2(here/'parent-source.mm',src)
        if key=='candidate':
            subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(patch)],cwd=root,check=True)
            assert expect.read_bytes()==(out/'v225-unified/runtime/PongMetalBridge.dylib').read_bytes()
        assert sha(src)==spec['source_sha256']
        obj,dll=make(root,src,arc,True)
        assert sha(obj)==spec['object_sha256'] and sha(dll)==spec['sha256']
        assert dll.read_bytes()==expect.read_bytes() and dll.stat().st_size==spec['bytes']
        subprocess.run(['codesign','--verify','--strict',dll],check=True)
        assert subprocess.check_output(['xcrun','dwarfdump','--uuid',dll],text=True).split()[1]==spec['uuid']
print('Confirmed the byte-exact signed v226 and v225 Metal inputs from the archived source delta.')
