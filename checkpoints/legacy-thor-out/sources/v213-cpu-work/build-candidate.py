"""Rebuild the actual ArmCpu translation unit with the v212 release compile command."""
from pathlib import Path
import json,subprocess,shutil
w=Path(__file__).resolve().parent
b=w.parent/'v212-integrated'
c=json.loads((b/'build-tree/build/armcpu/build-report.json').read_text())['command']
p=Path(c[c.index('-c')+1])
shutil.copyfile(p,w/p.name)
c[c.index('-c')+1]=str(w/p.name)
c[c.index('-o')+1]=str(w/'ArmCpu.o')
with (w/'compile.log').open('w') as out:subprocess.run(c,stdout=out,stderr=subprocess.STDOUT,check=True)
