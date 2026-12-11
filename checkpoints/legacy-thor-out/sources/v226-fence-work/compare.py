import re,json,statistics,pathlib
p=pathlib.Path(__file__).resolve().parent
f=next(p.parent.glob('recovery-v225-history-*/v225-*/timeline.tsv'))
l=f.read_text(errors='replace').splitlines()
rows={};waits=[]
for line in l:
 def times():return list(map(int,re.search(r't=([\d/]+)',line)[1].split('/')))
 m=re.search(r'PONG SWITCHER V(15[78]) (FRAME|WRITER|PRODUCER): swap=(\d+) sid=(\d+) ',line)
 if m:
  r=rows.setdefault(int(m[3]),{'sid':int(m[4])});assert r['sid']==int(m[4]);r[m[2]]=times()
  if m[2]=='WRITER':r['writers']=int(re.search('base=\d+/(\d+)',line)[1])
 if 'PONG GPU WAIT V167: pid=41 ' in line and 'request_ns=0 ' in line:
  m=re.search(r'acquire_us=(\d+)/(\d+)',line)
  if m and int(m[2])>=int(m[1])>0:waits.append(int(m[2])-int(m[1]))
records=[]
for k,r in rows.items():
 if 'PRODUCER' not in r:continue
 w=r['WRITER'];c=r['PRODUCER'];q=r['FRAME'];assert c[1]<q[0] and w[1]>=c[6] and w[1]<=c[7]
 records.append(dict(swap=k,sid=r['sid'],writers_at_reader=r['writers'],writer_begun_before_enqueued_us=q[0]-c[1],callback_after_submit_us=c[3]-c[2],cache_acquire_after_callback_us=c[4]-c[3],writer_wait_us=w[1]-w[0],resume_after_release_us=w[2]-w[1]))
j={'v225_uuid':f.parent.name,'fold2_revision':'49dee66811b6dc27c13ed54301dcda89924306e4','matched':records,'zero_timeout_slow_trace_us':{'n':len(waits),'min':min(waits),'median':statistics.median(waits),'max':max(waits),'callsite_attributed':False}}
print(json.dumps(j,indent=2))
