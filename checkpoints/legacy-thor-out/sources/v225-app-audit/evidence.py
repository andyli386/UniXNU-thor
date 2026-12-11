from pathlib import Path
import re,json,hashlib,struct
out=Path.cwd().parent
a=next(out.glob('recovery-v223-history-*/Data/mobile/Library/Logs/PongAppsInstall.txt')).read_bytes()
bp=next(out.glob('recovery-v224-history-*/Data/mobile/Library/Logs/PongAppsInstall.txt'));b=bp.read_bytes()
assert b.startswith(a)
tail=b[len(a):].decode()
stock=[{'id':m.group(1),'path':m.group(2)} for m in re.finditer(r'id=(\S+) state=present stock_verified=1 path=(\S+)',tail)]
def secs(file):
 blob=file.read_bytes();at=32;result={}
 for _ in range(struct.unpack_from('<I',blob,16)[0]):
  cmd,size=struct.unpack_from('<II',blob,at)
  if cmd==0x19:
   ns=struct.unpack_from('<I',blob,at+64)[0]
   for i in range(ns):
    sect=at+72+80*i;name,seg,addr,len_,offset=struct.unpack_from('<16s16sQQI',blob,sect)
    if offset:result[(seg.split(bytes([0]))[0]+b','+name.split(bytes([0]))[0]).decode()]=blob[offset:offset+len_]
  at+=size
 return blob,result
old,s1=secs(out/'v151-balanced-rows/runtime/thor-apps-install');control,s2=secs(Path('control/thor-apps-install'))
digest=hashlib.sha256(old).digest();ui=(out/'v224-unified/runtime/libpong-ui.dylib').read_bytes();assert ui.count(digest)>0
o=dict(mtime_in_capture=[f for f in json.loads(next(out.glob('recovery-v224-history-*/manifest.json')).read_text())['volumes']['Data']['extra_files'] if f.get('path','').endswith('PongAppsInstall.txt')],prefix=True,delta_bytes=len(b)-len(a),next_checkpoints=re.findall(r'CHECKPOINT next=(\d+)',tail),verified=stock,release_sha=digest.hex(),release_bytes=len(old),control_sha=hashlib.sha256(control).hexdigest(),control_bytes=len(control),pinned_in_actual_adapter=ui.count(digest),candidate_sha=hashlib.sha256(Path('candidate/thor-apps-install').read_bytes()).hexdigest(),release_and_control_identical_sections=[k for k in s1 if k in s2 and s1[k]==s2[k]],text={'actual':len(s1['__TEXT,__text']),'control':len(s2['__TEXT,__text']),'equal':s1['__TEXT,__text']==s2['__TEXT,__text']},test=Path('candidate.log').read_text().strip())
Path('audit.json').write_text(json.dumps(o,indent=2));print(o['delta_bytes'],o['next_checkpoints'],len(o['verified']),o['text'],o['pinned_in_actual_adapter'],o['test'])
