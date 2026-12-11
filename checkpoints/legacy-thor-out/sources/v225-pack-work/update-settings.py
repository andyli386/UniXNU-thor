"""Select a second verified signed Settings revision and replay its complete delta from v224."""
from pathlib import Path
import argparse,shutil,subprocess,sys,json,hashlib,fcntl
w=Path(__file__).resolve().parent;o=w.parent;p=o/'v225-unified/prepare';d=p/'settings';b=o/'v224-unified'
args=argparse.ArgumentParser()
args.add_argument('binary',type=Path)
args.add_argument('patch',type=Path)
args.add_argument('sha256')
args.add_argument('patch_sha256')
args.add_argument('uuid')
a=args.parse_args()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
previous={'candidate':sha(d/'libpong-settings-v185.dylib'),'patch_sha256':sha(d/'settings.patch'),'parent':sha(b/'runtime/libpong-settings-v185.dylib')}
assert sha(a.binary)==a.sha256!=previous['candidate'] and sha(a.patch)==a.patch_sha256
assert subprocess.check_output(['xcrun','dwarfdump','--uuid',a.binary],text=True).split()[1]==a.uuid
n='libpong-settings-v185.dylib';assert sha(b/'runtime'/n)==previous['parent']
lock=(p/'.scope.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
scope=json.loads((p/'scope.json').read_bytes())
entry=scope['settings']; assert entry['sha256']==previous['candidate']
r=(d/'replay.py').read_text()
assert r.count(previous['candidate'])==r.count(previous['patch_sha256'])==1
new=r.replace(previous['candidate'],a.sha256).replace(previous['patch_sha256'],a.patch_sha256)
d.joinpath('replay.py').write_text(new)
shutil.copy2(a.patch,d/'settings.patch');shutil.copy2(a.binary,d/n)
subprocess.run([sys.executable,'-IB',d/'replay.py'],check=True)
entry.update(sha256=a.sha256,uuid=a.uuid,bytes=a.binary.stat().st_size)
for token in ('ThorSettingsReturn-v225.bin',):
    assert token.encode() in (d/n).read_bytes() and token.encode() not in (b/'runtime'/n).read_bytes()
    if token not in scope['kernel_new_strings']:scope['kernel_new_strings'].append(token)
note='Persist bounded Settings return-gesture and navigation state records with the current boot identity so a freeze can be examined after restart.'
if note not in scope['changes']:scope['changes'].append(note)
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
subprocess.run([sys.executable,'-IB',p/'stage-settings.py','stage'],check=True)
print(n,a.sha256,a.uuid,entry['bytes'],sha(d/'settings.patch'))
