"""Verify shipped and restored arm64 userspace from pinned parent, this patch and the unchanged Rust archive."""
from pathlib import Path
import hashlib,json,shutil,subprocess,runpy,tempfile
w=Path(__file__).resolve().parent
o=next(d for d in w.parents if (d/'v226-unified/package-v226.py').is_file())
meta=json.loads((w/'selection.json').read_text())
parent=o/'v226-unified/prepare/metal'
arc=o/'v223-unified/prepare/metal/libpong_metal_bridge.a'
def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def apply(folder,patch):
    subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(patch)],cwd=folder,check=True)
assert sha(arc)==meta['archive_sha256'] and sha(w/meta['patch'])==meta['patch_sha256']
relink=runpy.run_path(str(o/'v221-unified/prepare/build-metal.py'))['make']
for name,old in [('parent',o/'v226-unified/runtime/PongMetalBridge.dylib'),('candidate',w/'PongMetalBridge.dylib')]:
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp).resolve()
        src=directory/'NativeBridgeMetalFrontend.mm'
        shutil.copyfile(parent/'control-source.mm',src)
        apply(directory,parent/'bridge.patch')
        if name=='candidate':apply(directory,w/meta['patch'])
        expected=meta[name]
        assert sha(src)==expected['source_sha256']
        obj,lib=relink(directory,src,arc,True)
        assert sha(obj)==expected['object_sha256'] and sha(lib)==expected['sha256'] and old.read_bytes()==lib.read_bytes()
        assert str(lib.stat().st_size)==str(expected['bytes'])
        assert subprocess.check_output(['xcrun','dwarfdump','--uuid',lib],text=True).split()[1]==expected['uuid']
print("Verified v226 control and signed restored Weather-compatible Metal, byte-for-byte.")
