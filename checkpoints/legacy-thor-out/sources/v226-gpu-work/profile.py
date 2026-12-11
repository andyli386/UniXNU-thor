from pathlib import Path
import re,json
w=Path(__file__).resolve().parent
p=next(w.parent.glob('recovery-v225-history-*/v225-*/timeline.tsv'))
t=p.read_text(errors='replace')
rx=r'\[gpu phase\] slot=0 pid=41 publish calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ acquire calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ hw=(\d+) missing=\d+ queue_total_us=\d+ queue_max_us=\d+ gpu_total_us=(\d+)'
rows=[[int(v) for v in row] for row in re.findall(rx,t)]; tot=list(map(sum,zip(*rows)));assert len(rows)>1
def stats(row):
    n,bytes_,dt,n1,bytes1,dt1,hw,gpu=row
    return {'publish_calls':n,'publish_mib_per_submit':bytes_/n/2**20,'publish_us_per_submit':dt/n,'acquire_calls':n1,'acquire_mib_per_call':bytes1/n1/2**20,'acquire_us_per_call':dt1/n1,'gpu_us':gpu/hw}
r={'source':str(p),'windows':len(rows),'all':stats(tot),'last_window':stats(rows[-1]),'imports':[]}
for addr,sid in [('0x20c89000',105),('0x26fb8000',106),('0x2b1a3000',107)]:
 a=re.search(r'PONG GPU LARGE IMPORT: pid=41 handle=(\d+) host=(0x[\da-f]+) iova='+addr+r' bytes=(\d+)',t)
 assert a
 h,host,sz=a.groups(); assert re.search('handoff surface import sid='+str(sid)+' host_va='+host,t)
 counts={phase:len(re.findall('phase='+phase+r' index=\d+ iova='+addr+' bytes='+sz,t)) for phase in ['publish','acquire']}
 r['imports'].append({'sid':sid,'host':host,'handle':int(h),'gpu_iova':addr,'bytes':int(sz),'sampled_implicit':counts,'enroll_reports':len(re.findall(r'PONG GPU FULLSCREEN ENROLL: pid=41 handle='+h+' host='+host,t))})
(w/'physical-v225.json').write_text(json.dumps(r,indent=2)+'\n')
