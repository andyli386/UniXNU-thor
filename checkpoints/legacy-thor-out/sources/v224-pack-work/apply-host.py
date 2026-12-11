from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,fcntl
root=Path(__file__).resolve().parents[1]/'v224-unified';p=root/'prepare'
q=argparse.ArgumentParser()
q.add_argument('patch',type=Path);q.add_argument('name');q.add_argument('sha')
a=q.parse_args();assert a.name.endswith('.patch') and Path(a.name).name==a.name
blob=a.patch.resolve().read_bytes();assert hashlib.sha256(blob).hexdigest()==a.sha
paths=[l[6:].split('\t')[0] for l in blob.decode().splitlines() if l.startswith('+++ b/')]
assert set(paths)=={'verify-channel-receipt.py'}
lock=(p/'.scope.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
scope=json.loads((p/'scope.json').read_bytes())
dest=p/a.name;assert not dest.exists()
subprocess.run(['patch','--dry-run','--fuzz=0','--batch','-s','-p1','-i',a.patch.resolve()],cwd=root,check=True)
dest.write_bytes(blob)
subprocess.run(['patch','--fuzz=0','--batch','-s','-p1','-i',dest],cwd=root,check=True)
scope['patches'].append(dict(file=dest.name,directory='.',sha256=a.sha))
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
