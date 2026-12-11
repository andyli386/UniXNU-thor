"""Corroborate Apple main-runloop stalls with numeric log plus independent begin/end ticks."""
from pathlib import Path
import re,json,struct,runpy,uuid
p=Path(__file__).resolve().parent; r=p.parent/'v223-settings-work'
meta=json.loads((p/'physical-v222.json').read_bytes());signed=[];floatmsgs=[]
for line in (r/'trace-all.tsv').read_text().splitlines():
    stamp,pid,typ,tid,fmt,flags,payload=line.split('\t')
    if (pid,tid)!=('269','3186'):continue
    data=bytes.fromhex(payload)
    if (fmt,typ,flags)==('30e926aa','4','516'):
        assert len(data)==18 and data[8:10]==bytes((0,8))
        floatmsgs.append((float(stamp),struct.unpack_from('<d',data,10)[0]))
    if (fmt,typ,flags)==('30e92a0e','6','33284'):
        assert data[20:22]==data[30:32]==bytes((2,8))
        assert b'com.apple.Preferences\0Completed Runloop Hang\0' in data
        signed.append((float(stamp),struct.unpack_from('<Q',data,22)[0],struct.unpack_from('<Q',data,32)[0]))
assert len(signed)==len(floatmsgs)==6
capture=Path(meta['source']).parent.parent
common=runpy.run_path(str(p.parent/'v204-freeze-repair-final/verify-captured-trial.py'))
man=json.loads((capture/'manifest.json').read_bytes());records=common['records_for'](capture)
records.update({row['path']:row for group in man['volumes']['Data'].values() if isinstance(group,list) for row in group if isinstance(row,dict) and row.get('sha256') and row.get('path')})
rates=set()
for path,record in records.items():
    if not path.endswith('.tracev3'):continue
    raw=common['recovered'](capture,record)
    if uuid.UUID(meta['boot']).bytes not in raw[:224]:continue
    num,den=struct.unpack_from('<II',raw,16);rates.add(1e9*den/num)
assert rates=={19_200_000};hz=rates.pop()

out=[]
for (stamp,b,e),(record,duration) in zip(signed,floatmsgs):
    assert abs(stamp-record)<.002 and e>b
    assert abs((e-b)/hz-duration)<0.0001
    begin,end=b/hz,e/hz
    assert abs(end-record)<.002
    out.append(dict(begin_s=begin,end_s=end,duration_ms=(end-begin)*1000,pushes=[n['touch'] for n in meta['nav'] if begin<=n['push']/1e6<end]))
print(json.dumps(out,indent=2));(p/'runloop-v222.json').write_text(json.dumps(out,indent=2)+'\n')
