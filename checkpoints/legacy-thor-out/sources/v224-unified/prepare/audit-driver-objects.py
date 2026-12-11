"""Compare linkable code and data in the compiled drivers with the v223 unified parent."""
import hashlib
import json
from pathlib import Path
import struct

out=Path(__file__).resolve().parents[2]
before=out/'v223-unified/build-tree/build'
after=Path(__file__).resolve().parents[1]/'build-tree/build'
kept=('armcpu','armdt-platform','firehose','native-ufs','pong-adreno','pong-power')
def sections(path):
    data=path.read_bytes()
    magic,_,_,kind,cmds,_,_,_=struct.unpack_from('<8I',data)
    assert magic==0xfeedfacf and kind==1,path
    start=32;sums={}
    for _ in range(cmds):
        cmd,length=struct.unpack_from('<II',data,start)
        if cmd==0x19:
            count=struct.unpack_from('<I',data,start+64)[0]
            for i in range(count):
                sect,seg,addr,size,off,_,_,_,flags=struct.unpack_from('<16s16sQQIIIII',data,start+72+80*i)
                name=sect.split(b'\0',1)[0].decode()
                segment=seg.split(b'\0',1)[0].decode()
                if segment in ('__DWARF','__LLVM') or name=='__compact_unwind' or not off:
                    continue
                sums[segment+'/'+name]=hashlib.sha256(data[off:off+size]).hexdigest()
        start+=length
    return sums
groups=[]
for d in kept:
    p=before/d
    objects=[q.relative_to(before) for q in p.glob('*.o')]
    assert {q.name for q in p.glob('*.o')}=={q.name for q in (after/d).glob('*.o')}
    groups.extend(objects)
special='xnu/ios-obj/DEVELOPMENT_ARM64_PONG/'
groups.extend(map(Path,(special+'bsd/DEVELOPMENT/kern_exec.o',special+'iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',special+'osfmk/DEVELOPMENT/task_policy.o')))
scope=json.loads((Path(__file__).resolve().parent/'scope.json').read_bytes())
for name in scope['changed_objects']:
    obj=Path(name)
    assert not obj.is_absolute() and '..' not in obj.parts
    if obj not in groups:
        groups.append(obj)
records={}
for n in sorted(groups):
    a=sections(before/n);b=sections(after/n)
    assert a and b,n
    expected=scope.get("independent_xnu_text",{}).get(str(n))
    if expected:
        assert b.get("__TEXT/__text")==expected,n
    diff=[k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)]
    records[str(n)]={'changed_sections':sorted(diff),'text_identical':a.get('__TEXT/__text')==b.get('__TEXT/__text')}
print(json.dumps(records,indent=2))
