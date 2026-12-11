"""Identify the Thor FAT file containing the exact domain used in the notifier query."""
import mmap,struct,json
from pathlib import Path
p=Path(__file__).resolve().parent
rec=p/'build/pd-domain.json'
r=json.loads(rec.read_bytes())
def u16(b,o):return struct.unpack_from('<H',b,o)[0]
def u32(b,o):return struct.unpack_from('<I',b,o)[0]
with Path(r['source']).open('rb') as f:
    buf=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
    sector=u16(buf,11);cl=buf[13]*sector;fat=u16(buf,14)*sector
    root=fat+buf[16]*u16(buf,22)*sector;root_end=root+u16(buf,17)*32
    data=(root_end+sector-1)//sector*sector
    assert u16(buf,22) and cl and buf[r['offset']:r['offset']+len(r['domain'])]==r['domain'].encode()
    target=2+(r['offset']-data)//cl
    def chain(start):
        seen=set()
        while 2<=start<0xfff0 and start not in seen:
            yield start
            seen.add(start)
            start=u16(buf,fat+start*2)
    def chunks(blocks):
        return b''.join(buf[data+(c-2)*cl:data+(c-1)*cl] for c in blocks)
    def names(b,folder):
        longname=[]
        for at in range(0,len(b),32):
            a=b[at:at+32]
            if len(a)<32 or not a[0]:break
            if a[0]==229:longname=[];continue
            if a[11]==15:
                x=a[1:11]+a[14:26]+a[28:32]
                longname.insert(0,x.decode('utf-16-le',errors='ignore').split('\x00')[0].replace('\uffff',''))
                continue
            short=a[:8].decode('ascii',errors='ignore').strip();ext=a[8:11].decode('ascii',errors='ignore').strip()
            label=''.join(longname) or (short+'.'+ext if ext else short)
            longname=[]
            if a[11]&8 or short in ('.','..'):continue
            blocks=list(chain(u16(a,26)))
            name=folder+'/'+label
            if target in blocks:
                n=blocks.index(target)*cl+(r['offset']-data)%cl
                assert n+len(r['domain'])<=u32(a,28)
                return name,n
            if a[11]&16:
                loc=names(chunks(blocks),name)
                if loc:return loc
    file,off=names(buf[root:root_end],'')
    r.update(fat_file=file,file_offset=off)
    rec.write_text(json.dumps(r,indent=2)+'\n')
    print(file,hex(off))
