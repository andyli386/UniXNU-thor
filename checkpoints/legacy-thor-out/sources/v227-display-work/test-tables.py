from pathlib import Path
import subprocess,re
w=Path(__file__).resolve().parent
old=w.parent/'v226-unified/device/drivers/PongAdreno/ArmSmmu4K/ArmSmmu4KLive.c'
new=w/'table-src/ArmSmmu4K/ArmSmmu4KLive.c'
func=re.findall(r'^ArmSmmu4KStatus (ArmSmmu4KLive\w+)\(',old.read_text(),re.M)
for mode,flags in [('normal',[]),('asan',['-fsanitize=address,undefined'])]:
 opts=['clang','-std=c11','-Os','-g','-fno-builtin']+flags
 obj=w/('tables-old-'+mode+'.o')
 subprocess.run(opts+['-D'+f+'=Old'+f for f in func]+['-c',str(old),'-o',str(obj)],check=True)
 exe=w/('tables-'+mode)
 subprocess.run(opts+['-I'+str(new.parent),str(w/'test-tables.c'),str(new),str(obj),'-o',str(exe)],check=True)
 with (w/('tables-'+mode+'.log')).open('w') as stream:
  subprocess.run([str(exe)],stdout=stream,check=True)
