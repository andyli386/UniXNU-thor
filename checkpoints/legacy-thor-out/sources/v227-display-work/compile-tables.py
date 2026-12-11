from pathlib import Path
import subprocess,json
w=Path(__file__).resolve().parent;base=w.parent/'v226-unified'; src=w/'table-src'; orig=base/'device/drivers/PongAdreno'
j=json.loads((base/'build-tree/build/pong-adreno/build-report.json').read_text())
for name in ('ArmSmmu4KLive','NativeAdrenoSmmuMemory','NativeAdrenoVm'):
 cmd=next(c for c in j['commands'] if '-o' in c and c[c.index('-o')+1].endswith('/'+name+'.o'))
 cmd=[s.replace(str(orig),str(src)) for s in cmd];cmd[cmd.index('-o')+1]=str(w/(name+'.arm64.o'))
 subprocess.run(cmd,check=True);print(name,flush=True)
