from pathlib import Path
import sys,json,collections,re,runpy,hashlib
cap=Path(sys.argv[1]);clock=runpy.run_path('v206-cadence/console-clock.py');co=clock['common']
boot=json.loads((cap/'manifest.json').read_text())['volumes']['Data']['app_diagnostics_darwin_boot']
rows=co['records_for'](cap)
for path,r in sorted(rows.items()):
 if '/PongConsole' not in path or not path.endswith('.txt'):continue
 b=co['recovered'](cap,r)
 raw=(cap/'Data'/path).read_bytes()
 s=r['crash_replay']['salvage']; tail=raw[s['offset']:s['offset']+s['length']]
 assert s['offset']==len(b) and hashlib.sha256(tail).hexdigest()==s['sha256']
 active=None;stamps=[];statuses=[];gaps=[]
 for l in co['complete_lines'](b):
  if l.startswith('Pong console capture BEGIN'):
   m=co['HEADER'].match(l);active=m[1].upper() if m else None
  if active!=boot:continue
  if (m:=clock['PREFIX'].match(l)):stamps.append(clock['stamp_us'](m[1],m[2],19200000))
  elif 'capture STATUS' in l:statuses.append(l)
  elif 'capture GAP' in l:gaps.append(l)
 end=b.rfind(b'\n')+1
 # A salvage zone is only a candidate continuation up to the first zero, bad byte or header change.
 after=(b[end:]+tail).split(b'\0',1)[0].splitlines(keepends=True) if active==boot else []
 salvage=[]
 for x in after:
  if not x.endswith(b'\n'):break
  try:l=x.rstrip(b'\n').decode('ascii')
  except UnicodeError:break
  if l.startswith('Pong console capture BEGIN'):break
  if (m:=clock['PREFIX'].match(l)):salvage.append((clock['stamp_us'](m[1],m[2],19200000),m[3]))
 print(path,r['crash_replay']['state'],len(b),s['length'],'latest_session',active,'timed',len(stamps),max(stamps,default=None),'retained status',statuses[-1:] ,'gaps_count',len(gaps),'salvage lines',len(salvage),salvage[-2:])
