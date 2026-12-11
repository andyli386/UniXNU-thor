"""Stage one rebuilt user library and compare the exact runtime, generated header and ABI."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,sys
q=argparse.ArgumentParser();q.add_argument('name',choices=['ui','settings']);q.add_argument('mode',choices=['stage','verify']);a=q.parse_args()
p=Path(__file__).resolve().parent;r=p.parent;b=r.parent/'v222-unified';scope=json.loads((p/'scope.json').read_bytes());entry=scope.get(a.name)
if not entry:raise SystemExit(0)
n=entry['name'];assert n=={'ui':'libpong-ui.dylib','settings':'libpong-settings-v185.dylib'}[a.name]
src=p/a.name/n;blob=src.read_bytes();meta=json.loads((r/'runtime/final-inputs.json').read_bytes())
ref=b/'runtime'/n;parent=json.loads((b/'runtime/final-inputs.json').read_bytes())['payloads'][n];assert hashlib.sha256(ref.read_bytes()).hexdigest()==parent['sha256']
sha=hashlib.sha256(blob).hexdigest()
assert sha==entry['sha256']!=parent['sha256'] and entry['bytes']==len(blob)
env={'ui':'THOR_UI_RUNTIME_STAGE_PATH','settings':'THOR_SETTINGS_V180_STAGE_PATH'}[a.name]
uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',src],text=True).split()[1];assert uuid==entry['uuid']!=parent['uuid']
assert subprocess.check_output(['xcrun','lipo','-archs',src],text=True).split()==['arm64']
ids=lambda f:subprocess.check_output(['xcrun','otool','-D',f],text=True).splitlines()[-1]
assert ids(src)==ids(ref)
subprocess.run(['codesign','--verify','--strict',src],check=True)
subprocess.run(['xcrun','dyld_info','-validate_only',src],check=True,stdout=subprocess.DEVNULL)
subprocess.run([sys.executable,'-IB',p/a.name/'replay.py'],check=True,stdout=subprocess.DEVNULL)
spec={k:entry[k] for k in ('sha256','uuid','bytes')};file=r/'runtime'/n
if a.mode=='stage':
    file.write_bytes(blob)
    if a.name=='ui': (r/'runtime/ui-tag.txt').write_text(entry['tag']+'\n')
    meta['payloads'][n]=spec
    (r/'runtime/final-inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
else:
    text=(r/'build-tree/.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h').read_text()
    assert text.count(f'#define {env} "{entry["stage_path"]}"')==1
    symbol={'ui':'thor_ui_runtime_payload','settings':'thor_settings_v180_payload'}[a.name]
    block=re.search(r'static const unsigned char '+symbol+r'\[\] = \{([^}]+)\};',text)
    assert block and bytes(int(i,16) for i in re.findall(r'0x([a-f0-9]{2})',block[1]))==blob
if a.name=='ui':
    tag=(r/'runtime/ui-tag.txt').read_text().strip()
    assert tag==entry['tag'] and entry['stage_path']==f'/private/var/pong/libpong-ui-{tag}.dylib'
assert meta['payloads'][n]==spec and file.read_bytes()==blob
