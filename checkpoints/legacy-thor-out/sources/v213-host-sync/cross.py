from pathlib import Path
import json,subprocess
d=Path(__file__).resolve().parent
report=d.parent/'v212-integrated/build-tree/build/pong-adreno/build-report.json'
for cmd in json.loads(report.read_text())['commands']:
    if any(t.endswith('NativeAdrenoUserClient.cpp') for t in cmd):
        src=Path(cmd[cmd.index('-c')+1])
        cmd[cmd.index('-c')+1]=str(d/src.name)
        cmd[cmd.index('-o')+1]=str(d/'NativeAdrenoUserClient.o')
        cmd.extend(['-iquote',str(src.parent)])
        subprocess.run(cmd,check=True);break
else:raise SystemExit('no production command')
