from pathlib import Path
import hashlib,struct,subprocess,json
d=Path(__file__).resolve().parent
a=d.parent.parent/'v222-unified/runtime/libpong-settings-v185.dylib';b=d/'runtime/libpong-settings-v185.dylib'
x,y=a.read_bytes(),b.read_bytes()
changes=[];covers=set()
def st(i,tag,n):covers.update(range(i,i+n));changes.append([i,n,tag])
assert len(x)==len(y) and x[:32]==y[:32]
at=32
for _ in range(struct.unpack_from('<I',x,16)[0]):
    cmd,n=struct.unpack_from('<II',x,at)
    assert (cmd,n)==struct.unpack_from('<II',y,at)
    if cmd==0x1b:st(at+8,'UUID',16)
    elif cmd==0x32:
        assert x[at+8:at+16]==y[at+8:at+16] and x[at+20:at+28]==y[at+20:at+28]
        st(at+16,'SDK',4);st(at+28,'linker',4)
    elif cmd==0xc:
        assert x[at+24:at+n]==y[at+24:at+n]
        if x[at+16:at+20]!=y[at+16:at+20]:st(at+16,'dependency_current_version',4)
    elif cmd==0x1d:
        o,z=struct.unpack_from('<II',x,at+8);assert (o,z)==struct.unpack_from('<II',y,at+8)
        st(o,'code_signature',z)
    at+=n
mismatch=[i for i,(v,w) in enumerate(zip(x,y)) if v!=w]
assert not (set(mismatch)-covers)
for f in (a,b):subprocess.run(['codesign','--verify','--strict',f],check=True)
result={'parent':hashlib.sha256(x).hexdigest(),'control':hashlib.sha256(y).hexdigest(),'different_bytes':len(mismatch),'differing_ranges_allowed':changes,'all_other_bytes_identical':True,'both_strict_codesign':True}
(d/'compare.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
