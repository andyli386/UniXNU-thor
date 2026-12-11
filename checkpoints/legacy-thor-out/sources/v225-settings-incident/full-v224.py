"""Re-read only current-boot Settings main-thread unified records."""
from pathlib import Path
import runpy,re,sys,json,struct
from uuid import UUID
work=Path(__file__).resolve().parent
clock=runpy.run_path(str(work.parent/'v224-settings-work/report-general.py'))
capture=Path(sys.argv[1]).resolve();uid=UUID(sys.argv[2])
reference=clock['report'](capture,uid)
(work/'general-v224.json').write_text(json.dumps(reference,indent=2)+'\n')
records=clock['common']['records_for'](capture)
lines,*_=clock['clock']['console'](capture,records,str(uid).upper())
meta=json.loads((capture/'manifest.json').read_bytes())
rows={r['path']:r for g in meta['volumes']['Data'].values() if isinstance(g,list) for r in g if isinstance(r,dict) and r.get('path') and r.get('sha256')}
taps,nav,*_=clock['timing'](lines)
threads={}
for pid,tid,*_ in nav:threads.setdefault(pid,set()).add(tid)
rawrows=set()
src=(work.parent/'v224-settings-work/report-general.py').read_text()
src=src[src.index('def firehose('):src.index('def trace(')]
src=src[:src.index('        if tid not in threads[pid]')] + """        if tid in threads[pid]:
            ticks=start_ticks+lo+(hi<<32)
            yield (ticks*numer/denom/1e9,pid,kind,tid,fmt,_,payload)
"""
exec(src)
for path in reference['matched_trace_files']:
    raw=clock['common']['recovered'](capture,rows[path])
    num,den=struct.unpack_from('<II',raw,16)
    pids={}
    for tag,data in clock['chunks'](raw):
        if tag==0x600b:pids=clock['catalog'](data)
        if tag==0x600d:
            for tag2,body in clock['chunks'](clock['decompress'](data)):
                if tag2==0x6001:rawrows.update(firehose(body,pids,threads,num,den))
decode=(work.parent/'v223-settings-work/decode.py').read_text()
exec(decode[:decode.index('rows=[]')])
with (work/'resolved.tsv').open('w') as w:
    for t,pid,kind,tid,fmt,fl,body in sorted(rawrows):
        txt=' '.join(x.decode() for x in re.findall(rb'[\x20-\x7e]{3,}',body))
        print(f'{t:.6f}',pid,tid,kind,f'{fmt:x}',fl,string(f'{fmt:x}'),txt,sep='\t',file=w)
print(len(rawrows),'main thread events',threads,'General',len(reference['general']),'taps',len(taps),'all nav records',len(nav))
