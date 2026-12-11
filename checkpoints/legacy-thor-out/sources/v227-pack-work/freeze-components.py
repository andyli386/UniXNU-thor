from pathlib import Path
import hashlib,json,re
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';b=o/'v226-unified'
s=p/'scope.json';d=json.loads(s.read_bytes())
data={'ThorBatterySource.o':'f29b61725673bc13c1362eab80477d9fb5998e0eb74b70675c21639b4a398f86','ThorBatterySource.late.o':'be43251fe142ace389bb587d600153297d0e4ea81ca7f08536e74e2cfb9b9bc1'}
for n,h in data.items():
 key='pong-power/'+n
 assert hashlib.sha256((o/'v227-analysis/adsp/cross/candidate'/n).read_bytes()).hexdigest()==h
 d['changed_objects'].append(key);d['independent_driver_objects'][key]=h
d['link_aliases']={'pong-power/ThorBatterySource.o':'ThorBatterySource.late.o'}
firmware_files=['device/drivers/NativeUfs/'+n for n in ('PongUfsTransport.cpp',)]
for name in firmware_files:assert (r/name).read_bytes()==(b/name).read_bytes()
old=json.loads((b/'prepare/source-lock.json').read_bytes());tokens=['battery-cold-hashes.txt','battery-cold-test.log']
for n in tokens:assert hashlib.sha256((b/'prepare/evidence'/n).read_bytes()).hexdigest()==old['files']['prepare/evidence/'+n]
s.write_text(json.dumps(d,indent=2)+'\n')
e=w/'evidence.json';x=json.loads(e.read_bytes())
for group,files,src in [
 ('cape',['stage-cape-pp.py','cape-stage.log','cape-stage.status','object-hashes.json','compile-base.py'],'v227-dpu-work'),
 ('adsp',['prepare.py','check.log','test-handoff.cpp','cross.py','cross.log','cross.status'],'v227-analysis/adsp'),
 ('firmware',tokens,'v226-unified/prepare/evidence'),
 ('vk',['verify.cpp','results.txt','status'],'v227-intake/vk-audit')]:
 x[group]={n:src+'/'+n for n in files}
e.write_text(json.dumps(x,indent=2)+'\n')
