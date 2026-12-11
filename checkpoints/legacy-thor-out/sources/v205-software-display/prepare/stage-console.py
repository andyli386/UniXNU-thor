from pathlib import Path
import hashlib,json,runpy,shutil,subprocess,sys
out=Path(__file__).resolve().parents[1]
base=out.parent/'v204-freeze-repair-final'
src=out/'build-tree/.cache/xnu-work/bsd/kern'
path,digest,uid=Path(sys.argv[1]),sys.argv[2],sys.argv[3]
info=runpy.run_path(str(out.parent/'v200-turnip-ab-candidate/package-v200.py'))['MACHO']
name='libpong-console-v205.dylib'; data=path.read_bytes()
sha=lambda data:hashlib.sha256(data).hexdigest()
assert sha(data)==digest and len(data)<512*1024 and info(data)['install_name']=='/pong/'+name and info(data)['uuid']==uid
subprocess.run(['codesign','--verify','--strict',str(path)],check=True)
shutil.copy2(path,out/'runtime'/name)
r=json.loads((base/'runtime/final-inputs.json').read_bytes())
r['payloads'].pop('libpong-console-v204.dylib')
r['payloads'][name]=dict(sha256=digest,bytes=len(data),uuid=uid)
r['diagnostic_stage_path']='/private/var/thor-console-v205/'+name
lines=['#define THOR_CONSOLE_V172_STAGE_PATH "'+r['diagnostic_stage_path']+'"','static const unsigned char thor_console_v172_payload[] = {']
lines.extend('  '+','.join(f'0x{b:02x}' for b in data[i:i+16])+',' for i in range(0,len(data),16))
(src/'thor_console_v172_payload.h').write_text('\n'.join(lines+['};','']))
exe=src/'kern_exec.c'; s=exe.read_text()
assert s.count('thor-console-v204')==2 and s.count('THOR CONSOLE V204')==3
s=s.replace('thor-console-v204','thor-console-v205').replace('THOR CONSOLE V204','THOR CONSOLE V205');exe.write_text(s)
(out/'runtime/final-inputs.json').write_text(json.dumps(r,indent=2)+'\n')
