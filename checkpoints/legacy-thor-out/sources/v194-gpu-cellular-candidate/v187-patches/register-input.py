import hashlib,json,subprocess,sys
from pathlib import Path
p=Path(__file__).resolve().parent
out=p.parent
def record(name,default):
    f=p/name
    return json.loads(f.read_text()) if f.exists() else default
def store(name,obj):
    (p/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def shell(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args])
def append_entry(name,value):
    f=p/name
    lines=f.read_text().splitlines()
    if value not in lines:
        lines.append(value)
        f.write_text('\n'.join(lines)+'\n')
mode=sys.argv[1]
if mode=='xnu':
    label,repo,sha,rel,hashstring=sys.argv[2:]
    repo=Path(repo).resolve(strict=True)
    assert shell(repo,'rev-parse',sha+'^{commit}').decode().strip()==sha
    assert shell(repo,'merge-base','--is-ancestor','4413aaec9460b05ec75a5c19b79d72cf74050570',sha)==b''
    payload=shell(repo,'show',sha+':'+rel)
    if hashlib.sha256(payload).hexdigest()!=hashstring:raise ValueError(rel)
    # Materialize the commit object so later working-tree edits cannot enter a release.
    inputs=p/'pending'
    inputs.mkdir(exist_ok=True)
    dest=inputs/Path(rel).name
    if dest.exists() and dest.read_bytes()!=payload:raise ValueError(f'Patch collision: {dest}')
    dest.write_bytes(payload)
    info=record('source-commits.json',{})
    info[label]=sha
    store('source-commits.json',info)
elif mode=='marker':
    marker,*artifacts=sys.argv[2:]
    append_entry('markers.txt',marker)
    if artifacts:
        records=record('linked-stages.json',[])
        row={'marker':marker,'artifacts':artifacts}
        if row not in records:
            records.append(row);store('linked-stages.json',records)
elif mode=='symbol':
    append_entry('linked-symbols.txt',sys.argv[2])
else:
    raise ValueError(mode)
