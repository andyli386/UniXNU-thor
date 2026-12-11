from pathlib import Path
import subprocess,json,hashlib,sys,shutil,tempfile
staging=Path.cwd()/'v187-patches'
def git(directory,*args):
    return subprocess.run(['git','-C',str(directory),*args],capture_output=True,check=True).stdout
def load_record(path):
    return json.loads(path.read_text()) if path.exists() else {}
def digest(data):
    return hashlib.sha256(data).hexdigest()
def save(path,data):
    path.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
name,repo,old,revision=sys.argv[1:]
repo=Path(repo).resolve(strict=True)
sources=Path.cwd()/'device/drivers'/name
assert sources.resolve(strict=True)==sources
paths=git(repo,'diff','--no-renames','--name-only','-z',old,revision).decode().split('\0')[:-1]
paths = [rel for rel in paths if Path(rel).suffix.lower() in {'.h','.c','.cc','.cpp','.hpp','.cxx','.s','.inc','.inl'}
         and not any(part.lower() in {'test','tests','tools'} for part in Path(rel).parts)]
assert paths
patch=git(repo,'diff','--binary','--no-renames',old,revision,'--',*paths)
source_record=load_record(staging/'device.json')
commits=load_record(staging/'source-commits.json')
add={}
for rel in paths:
    file=sources/rel
    if file.resolve()!=file or not file.is_relative_to(sources): raise ValueError(rel)
    before=subprocess.run(['git','-C',str(repo),'cat-file','-e',old+':'+rel],capture_output=True)
    if before.returncode==0:
        if not file.is_file() or file.read_bytes()!=git(repo,'show',old+':'+rel): raise ValueError('different from prior build: '+rel)
    elif file.exists():
        raise ValueError('new tracked file collides with existing file: '+rel)
    after=git(repo,'show',revision+':'+rel)
    add['drivers/'+name+'/'+rel]=digest(after)
target=staging/f'{name}-{revision[:12]}.patch'
if target.exists() and target.read_bytes()!=patch: raise ValueError(target)
target.write_bytes(patch)
with tempfile.TemporaryDirectory(prefix='verify-component.',dir=staging) as folder:
    shadow=Path(folder)
    subprocess.run(['git','init','-q',str(shadow)],check=True)
    for rel in paths:
        local=shadow/rel
        local.parent.mkdir(exist_ok=True,parents=True)
        if (sources/rel).is_file(): shutil.copy2(sources/rel,local)
    for flags in (['--check','--whitespace=error'],['--whitespace=error']):
        git(shadow,'apply',*flags,str(target))
    for rel in paths:
        local=shadow/rel
        assert digest(local.read_bytes())==add['drivers/'+name+'/'+rel]
    for rel in paths:
        local=sources/rel
        local.parent.mkdir(exist_ok=True,parents=True)
        local.write_bytes((shadow/rel).read_bytes())
for rel,expected in add.items():
    if digest((Path.cwd()/'device'/rel).read_bytes())!=expected: raise ValueError(rel)
source_record.update(add)
commits[name]=revision
save(staging/'device.json',source_record)
save(staging/'source-commits.json',commits)
print('Integrated',name,revision,'files',paths)
