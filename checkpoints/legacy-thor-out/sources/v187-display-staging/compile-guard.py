import json,pathlib,subprocess,runpy,tomllib
p=pathlib.Path(__file__).resolve().parent
x=json.loads(next(pathlib.Path('thor-out/v186-cellular/build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT').glob('MiniIOMobileFramebuffer.cpo.json')).read_text().strip().rstrip(','))
args=[str(p/'guarded.cpp') if a==x['file'] else a for a in x['arguments']]
args+=['-iquote',str(pathlib.Path(x['file']).parent)]
args[args.index('-o')+1]=str(p/'presenter187guard.cpo')
with (p/'arm64-guard.log').open('w') as f:r=subprocess.run(args,cwd=x['directory'],stdout=f,stderr=subprocess.STDOUT)
print('clang rc',r.returncode);print('\n'.join(x for x in (p/'arm64-guard.log').read_text().splitlines() if 'error:' in x)[:1500]);assert not r.returncode
h=runpy.run_path('thor-out/v164-frame-modem/pack-v164.py');img=pathlib.Path('thor-out/v186-cellular/boot-thor-unixnu-v186-cellular.img'); off,*_=h['android_layout'](img)
src=tomllib.loads(h['fat_read'](f'{img}@@{off}',h['TOML']).decode());a=next(e['args'] for e in src['entry'] if e.get('type')=='xnu');print('bootarg bytes',len(a),'DPU interaction options',[v for v in a.split() if 'interaction' in v])
