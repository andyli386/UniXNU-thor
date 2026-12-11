"""Check source reproduction across the SDK update, including archived original link metadata."""
from pathlib import Path
import struct,sys,subprocess,tempfile,hashlib
base,build=map(Path,sys.argv[1:])
def sections(data):
    p=32;res=[];cs=None
    for i in range(struct.unpack_from('<I',data,16)[0]):
        k,n=struct.unpack_from('<II',data,p)
        if k==0x1d:cs=struct.unpack_from('<I',data,p+8)[0]
        res.append((k,p,n));p+=n
    assert cs and p<cs
    return res,cs
raw=base.read_bytes();trial=bytearray(build.read_bytes())
a,cut=sections(raw);b,cut2=sections(trial);assert a==b and cut==cut2
diff=[]
for k,p,n in a:
    if raw[p:p+n]==trial[p:p+n]:continue
    assert k in (0x1b,0x32,0xc),(k,p)
    if k==0xc:
        assert raw[p:p+16]==trial[p:p+16] and raw[p+24:p+n]==trial[p+24:p+n]
    diff.append(k);trial[p:p+n]=raw[p:p+n]
assert sorted(diff)==sorted([0x1b,0x32,0xc,0xc]) or not diff
assert trial[:cut]==raw[:cut] and len(trial)==len(raw)
with tempfile.TemporaryDirectory() as f:
    q=Path(f)/base.name;q.write_bytes(trial)
    subprocess.run(['codesign','--force','--sign','-','--pagesize','4096',q],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    assert q.read_bytes()==raw
print('PASS original Mach-O fully reproduced with archived UUID/SDK/dependency versions, including a fresh signature')
