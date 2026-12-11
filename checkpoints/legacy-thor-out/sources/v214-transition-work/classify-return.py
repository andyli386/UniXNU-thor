"""Read v214 terminal receipts within the APFS-recovered journal boundary."""
import argparse,json,sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('capture',type=Path);args=p.parse_args();root=args.capture
if (root/'capture.status').read_text().strip()!='0':sys.exit('capture did not complete')
m=json.loads((root/'manifest.json').read_bytes());boot=m['volumes']['Data']['app_diagnostics_darwin_boot']
j=json.loads((root/'freeze-evidence.json').read_bytes());assert j['recovery_boot']==m['boot_id']
by_bg={}; witnessed={}
for row in sorted((e for e in j['events'] if e['boot']==boot and e['line'].startswith('thor-return-v214 ')),key=lambda r:(r['role'],r['seq'])):
 words=dict(word.split('=',1) for word in row['line'].split()[1:] if '=' in word)
 if row['role']=='runningboardd' and 'bg_us' in words:
  words['sequence']=row['seq'];by_bg[int(words['bg_us'])]=words
 elif words.get('stage')=='worker-alive':
  witnessed.setdefault(int(words['down_us']),{})[row['role']]=int(words['sample_us'])
print(json.dumps({'boot':boot,'capture_xid':m['volumes']['Data']['xid'],'backgrounds':[
 {**row,'worker_witnesses':witnessed.get(int(row.get('down_us',0)),{})} for _,row in sorted(by_bg.items())],
 'witnesses_without_background':{t:w for t,w in witnessed.items() if not any(int(r.get('down_us',0))==t for r in by_bg.values())}},indent=2))
