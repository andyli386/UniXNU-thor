"""Stage one rebuilt user library and compare the exact runtime, generated header and ABI."""
from pathlib import Path
import argparse,hashlib,json,re,shutil,subprocess,sys
q=argparse.ArgumentParser();q.add_argument('mode',choices=['stage','verify']);a=q.parse_args()
p=Path(__file__).resolve().parent;r=p.parent;b=r.parent/'v224-unified';scope=json.loads((p/'scope.json').read_bytes())
entry=scope.get('settings')
if entry is None:raise SystemExit(0)
n=entry['name'];assert n=='libpong-settings-v185.dylib'
src=p/"settings"/n;blob=src.read_bytes();meta=json.loads((r/'runtime/final-inputs.json').read_bytes())
ref=b/'runtime'/n;parent=json.loads((b/'runtime/final-inputs.json').read_bytes())['payloads'][n];assert hashlib.sha256(ref.read_bytes()).hexdigest()==parent['sha256']
sha=hashlib.sha256(blob).hexdigest()
assert sha==entry['sha256']!=parent['sha256'] and entry['bytes']==len(blob)
env='THOR_SETTINGS_V180_STAGE_PATH'
uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',src],text=True).split()[1];assert uuid==entry['uuid']!=parent['uuid']
assert subprocess.check_output(['xcrun','lipo','-archs',src],text=True).split()==['arm64']
ids=lambda f:subprocess.check_output(['xcrun','otool','-D',f],text=True).splitlines()[-1]
assert ids(src)==ids(ref)
subprocess.run(['codesign','--verify','--strict',src],check=True)
subprocess.run(['xcrun','dyld_info','-validate_only',src],check=True,stdout=subprocess.DEVNULL)
subprocess.run([sys.executable,'-IB',p/"settings"/'replay.py'],check=True,stdout=subprocess.DEVNULL)
spec={k:entry[k] for k in ('sha256','uuid','bytes')};file=r/'runtime'/n
if a.mode=='stage':
    file.write_bytes(blob)
    meta['payloads'][n]=spec
    (r/'runtime/final-inputs.json').write_text(json.dumps(meta,indent=2)+'\n')
else:
    text=(r/'build-tree/.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h').read_text()
    assert text.count(f'#define {env} "{entry["stage_path"]}"')==1
    symbol='thor_settings_v180_payload'
    block=re.search(r'static const unsigned char '+symbol+r'\[\] = \{([^}]+)\};',text)
    assert block and bytes(int(i,16) for i in re.findall(r'0x([a-f0-9]{2})',block[1]))==blob
assert meta['payloads'][n]==spec and file.read_bytes()==blob
