from pathlib import Path
import subprocess as sp,time,re,datetime
p=Path.cwd();host=p/'v219-frozen-swipe-20261124-123631-odvj7gdh';seen={'0x100d0c02c'}
def run(a,t=4):
 try:return sp.run(a,text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=t).stdout
 except sp.TimeoutExpired:return ''
def get_id():
 s=run(['/usr/sbin/ioreg','-p','IOUSB','-w0'])
 return re.findall(r'Android@[0-9a-fA-F]+[^\n]*?id (0x[0-9A-Fa-f]+)',s)
end=time.monotonic()+110
with (host/'listener-any-port.log').open('w',buffering=1) as f:
 while time.monotonic()<end:
  if (host/'watch-any-port.stop').exists():break
  seenid=get_id()
  recovery='recovery'==run(['/opt/homebrew/bin/adb','-s','THOR_SERIAL_NOT_SET','get-state']).strip()
  if recovery or any(x not in seen for x in seenid):
   seen.update(seenid); print(datetime.datetime.now(),recovery,seenid,file=f)
   r=sp.run(['/opt/homebrew/bin/python3.13','-u',str(host/'capture-session.py')],stdout=f,stderr=sp.STDOUT)
   if not r.returncode or recovery:break
  time.sleep(1)
 print('listener end',datetime.datetime.now(),file=f)

