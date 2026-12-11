from pathlib import Path
import hashlib,json,subprocess,sys
w=Path(__file__).resolve().parent
o=w.parent
r={}
for mo in ('baseline','combined'):
 cmd=[sys.executable,'-IB',str(o/'v226-pack-work/independent-ufs.py'),mo]
 run=subprocess.run(cmd,text=True,capture_output=True)
 if run.returncode: raise RuntimeError(run.stderr)
 data=json.loads(run.stdout)
 r[mo]=data['objects']['native-ufs/PongUfsTransport.o']
 if mo=='combined': assert any(f.endswith('ThorAdspFirmwareAccess.inc') for f in data['patched_files'])
 assert r[mo]==hashlib.sha256((o/('v225-unified' if mo=='baseline' else 'v226-unified')/'build-tree/build/native-ufs/PongUfsTransport.o').read_bytes()).hexdigest()
(w/'compile.json').write_text(json.dumps(r,indent=2)+'\n')
