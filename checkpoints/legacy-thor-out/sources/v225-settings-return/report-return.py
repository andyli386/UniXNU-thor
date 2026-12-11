"""Decode a single verified boot's partial or complete Settings return observations."""
from pathlib import Path
from uuid import UUID
import argparse, collections, json, re, runpy, struct,zlib
FILE='mobile/Library/Logs/ThorSettingsReturn-v225.bin'
symbolize=runpy.run_path(str(Path(__file__).resolve().parent.parent/'v225-settings-sampler/symbols/symbolize.py'))
uuid_offset=r'(?:-|[\dA-F]{8}-(?:[\dA-F]{4}-){3}[\dA-F]{12}\+[a-f0-9]{1,8})'
pat=re.compile(r'return225 token=([1-4]) touch=(\d+) window=(\d+) stage=([a-z-]+) at=(\d+) arg=(\d+) origin=(\d+)(?: last=(\d+) pc=('+uuid_offset+r') lr=('+uuid_offset+r'))?\n')
checks=('probe','ack','delayed','sample')
stages={'edge','native-interactive','handler-enter','handler-return','handler-throw','pop-enter','pop-return','interactive','outcome',*checks}
def parse(raw,boot):
 if len(raw)>65536:raise ValueError('oversized journal')
 rows=[];invalid=[];other=0
 for i in range(len(raw)//512):
  b=raw[i*512:(i+1)*512]
  if b==bytes(512):continue
  try:
   seq,instance,pid,role,n=struct.unpack_from('<QQIBxH',b,8)
   u=UUID(b[32:68].decode())
   if b[:4]!=b'TSJ1' or not 0<instance<=seq or (seq-1)%128!=i or not pid or role!=3 or not 1<=n<=383 or zlib.crc32(b[:508])!=struct.unpack_from('<I',b,508)[0]:raise ValueError()
   m=pat.fullmatch(b[68:68+n].decode('ascii'))
   if not m:raise ValueError()
   token,touch,window=map(int,m.groups()[:3]);stage=m[4]
   at,arg,origin=map(int,m.groups()[4:7]);last=int(m[8]) if m[8] else None
   if not window or touch>window or at<window or stage not in stages:raise ValueError()
   if stage in checks and not 0<=arg<4:raise ValueError()
   if stage in ('handler-enter','handler-return','handler-throw') and not 1<=arg<=4:raise ValueError()
   if (stage=='sample')!=(last is not None) or (last is not None and last<at):raise ValueError()
   if stage in ('ack','delayed','sample') and not window<=origin<=at:raise ValueError()
   if stage=='outcome' and not 2<=arg<=7:raise ValueError()
   if u!=boot:other+=1;continue
   rows.append(dict(seq=seq,instance=instance,pid=pid,token=token,touch=touch,window=window,stage=stage,
      time_us=at,arg=arg,origin_us=origin,sample_end_us=last,pc=m[9],lr=m[10]))
  except (ValueError,UnicodeError):invalid.append(i)
 grouped=collections.defaultdict(list)
 for r in sorted(rows,key=lambda r:r['seq']):
  grouped[r['instance'],r['pid'],r['token'],r['touch'],r['window']].append(r)
 events=[]
 for (instance,pid,tok,t,w),records in grouped.items():
  def select(s):return [r for r in records if r['stage']==s]
  probes={}
  for r in select('probe'):
   probes[r['arg'],r['time_us']]=r
  acks=[]
  for r in select('ack'):
   if (r['arg'],r['origin_us']) in probes:
    acks.append(dict(due_ms=(500,1500,3000,5000)[r['arg']],main_queue_latency_us=r['time_us']-r['origin_us']))
  active=[r for r in select('sample') if (r['arg'],r['origin_us']) in probes]
  events.append(dict(instance=instance,pid=pid,token=tok,touch_us=t,window_us=w,
    native_interactive=bool(select('interactive')),native_outcomes=[r['arg'] for r in select('outcome')],
    acknowledgements=acks,attributed_samples=active,records=records))
 return dict(boot=str(boot).upper(),invalid_slots=invalid,partial_bytes=len(raw)%512,other_boot_slots=other,events=events)
def report(cap,boot):
 data=json.loads((cap/'manifest.json').read_bytes())
 inventory=json.loads((cap/'console-history.json').read_bytes())
 if not data['verified_zero_writes'] or (cap/'capture.status').read_text().strip()!='0' or not any(str(boot).upper() in ids for key,ids in inventory.items() if key.startswith('corroborated_v')):
  raise ValueError('unverified capture or uncorroborated boot')
 rows=[r for g in data['volumes']['Data'].values() if isinstance(g,list) for r in g if isinstance(r,dict) and r.get('path')==FILE and r.get('sha256')]
 if not rows:return dict(journal='absent',**parse(b'',boot))
 if len({r['sha256'] for r in rows})!=1:raise ValueError('conflicting journal extents')
 com=runpy.run_path(str(Path(__file__).resolve().parent.parent/'v204-freeze-repair-final/verify-captured-trial.py'))
 result=parse(com['recovered'](cap,rows[0]),boot)
 points=[r for a in result['events'] for r in a['attributed_samples']]
 def key(register,value):
  return None if value=='-' else symbolize['sample'](register+':'+value.replace('+',':'))
 keys=list(dict.fromkeys(k for r in points for reg in ('pc','lr') if (k:=key(reg.upper(),r[reg]))))
 hits=symbolize['resolve'](symbolize['DSC'],[symbolize['PREFS']],keys) if keys else []
 answers=dict(zip(keys,hits,strict=True))
 for point in points:
  for reg in ('pc','lr'):
   point[reg+'_symbol']=answers.get(key(reg.upper(),point[reg]))
 return dict(journal='present',**result)
if __name__=='__main__':
 args=argparse.ArgumentParser(description=__doc__);args.add_argument('capture',type=Path);args.add_argument('boot',type=UUID)
 a=args.parse_args();print(json.dumps(report(a.capture.resolve(),a.boot),indent=2))
