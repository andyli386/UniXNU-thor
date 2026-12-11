"""Record only the version-specific inputs and outputs selected for this release."""
from pathlib import Path
import hashlib, json, fcntl, shutil
w=Path(__file__).resolve().parent
out=w.parent
p=out/'v224-unified/prepare'
e=p/'evidence'
def sha(file):
    with file.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
items=json.loads((w/'evidence.json').read_bytes())
for group,files in items.items():
    if not group.replace('-','').isalnum(): raise ValueError(group)
    for dest,src in files.items():
        if Path(dest).name!=dest or Path(src).is_absolute() or '..' in Path(src).parts:raise ValueError((dest,src))
        file=out/src
        if not file.is_file(): raise FileNotFoundError(file)
        target=e/(group+'-'+dest)
        shutil.copyfile(file,target)
        if sha(file)!=sha(target): raise ValueError(file)
scope_path=p/'scope.json'
lock=(p/'.scope.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX)
scope=json.loads(scope_path.read_bytes())
scope['evidence']={f.name:sha(f) for f in sorted(e.iterdir()) if f.is_file()}
scope_path.write_text(json.dumps(scope,indent=2)+'\n')
