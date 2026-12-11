from pathlib import Path
import hashlib,json,shutil,subprocess,tempfile,sys
here=Path(__file__).resolve().parent
out=next(x for x in here.parents if (x/'v226-unified/package-v226.py').exists())
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
with tempfile.TemporaryDirectory(dir=out) as work:
    w=Path(work);src=here/'build-turnip.py'
    shutil.copy2(src,w/src.name)
    subprocess.run([sys.executable,'-IB',w/src.name],check=True)
    m=json.loads((here/'turnip-build.json').read_bytes())
    assert m==json.loads((w/'turnip-build.json').read_bytes())
    patch='0001-bound-specific-timeline-waits.patch'
    assert (w/patch).read_bytes()==(here/patch).read_bytes()
    name='libvulkan_freedreno.dylib'
    for who,reference in [('control',out/'v226-unified/runtime'/name),('candidate',here/name)]:
        blob=w/who/name
        assert sha(blob)==m[who]['binary_sha256'] and blob.read_bytes()==reference.read_bytes(),who
        subprocess.run(['codesign','--verify','--strict',blob],check=True)
        subprocess.run(['xcrun','dyld_info','-validate_only',blob],check=True,stdout=subprocess.DEVNULL)
        assert subprocess.check_output(['xcrun','lipo','-archs',blob],text=True).split()==['arm64']
        print(who,m[who]['binary_sha256'],subprocess.check_output(['xcrun','dwarfdump','--uuid',blob],text=True).split()[1])
