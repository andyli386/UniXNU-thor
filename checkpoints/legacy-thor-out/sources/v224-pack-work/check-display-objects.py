"""Recompile the two display units from the v223 source plus the selected v224 patches."""
import argparse,hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
w=Path(__file__).resolve().parent
out=next(d for d in w.parents if (d/'v223-unified/package-v223.py').exists())
r=out/'v224-unified';base=out/'v223-unified';p=r/'prepare'
mode=argparse.ArgumentParser();mode.add_argument('mode',choices=('base','candidate'));arg=mode.parse_args()
section_module=p/'audit-driver-objects.py'
env={'__file__':str(section_module)};exec(section_module.read_text().split('groups=[]')[0],env)
src=Path('iokit/Kernel')
xpart=Path('build-tree/.cache/xnu-work')
objdir=Path('xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT')
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve();(root/'iokit').mkdir()
    subprocess.run(['cp','-cRp',base/xpart/src,root/src],check=True)
    if arg.mode=='candidate':
        scope=json.loads((p/'scope.json').read_bytes())
        for patch in scope['patches']:
            if patch['directory']!=str(xpart):continue
            fn=p/patch['file'];assert digest(fn)==patch['sha256']
            paths=[l[6:].split('\t')[0] for l in fn.read_text().splitlines() if l.startswith('+++ b/')]
            if not paths or not all(Path(i).parent==src for i in paths):raise ValueError(paths)
            subprocess.run(['patch','--fuzz=0','--batch','-s','-p1','-i',fn],cwd=root,check=True)
        for name in ('MiniIOSurface.cpp','MiniIOSurface.h','MiniIOMobileFramebuffer.cpp'):
            assert digest(root/src/name)==digest(r/xpart/src/name),name
    sums={}
    for name in ('MiniIOSurface','MiniIOMobileFramebuffer'):
        obj=objdir/(name+'.cpo');file=base/'build-tree/build'/obj
        record=json.loads(Path(str(file)+'.json').read_text().strip().removesuffix(','))
        cmd=list(record['arguments'])
        s=src/(name+'.cpp')
        cmd[cmd.index(str(base/xpart/s))]=str(root/s)
        dest=root/(name+'.cpo')
        cmd[cmd.index('-o')+1]=str(dest)
        for key,ext in [('-MF','d'),('-MJ','json')]:
            if key in cmd:cmd[cmd.index(key)+1]=str(root/(name+'.'+ext))
        cmd.extend(['-iquote',str((base/xpart/s).parent)])
        subprocess.run(cmd,cwd=record['directory'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        text=env['sections'](dest)['__TEXT/__text']
        sums[str(obj)]=text
        if arg.mode=='base':assert text==env['sections'](file)['__TEXT/__text'],name
    print(json.dumps(sums,indent=2))
