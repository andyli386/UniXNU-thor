from pathlib import Path
import json,sys,time,subprocess
here=Path(__file__).resolve().parent
target=here.parent/'v226-unified'
until=time.monotonic()+600
while time.monotonic()<until:
   ready=target/'prepare/final-release.status'
   if ready.is_file() and ready.read_text().strip()=='0' and (target/'unified-verification.json').is_file(): break
   time.sleep(2)
else:sys.exit('Timed out awaiting formal release')
record=json.loads((target/'unified-verification.json').read_bytes())
run=subprocess.run([sys.executable,'-IB',here/'temporary-boot.py',record['image_sha256']],capture_output=True,text=True,timeout=180)
print(run.stdout+run.stderr,flush=True)
sys.exit(run.returncode)
