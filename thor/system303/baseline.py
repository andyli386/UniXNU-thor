import os,sys,hashlib,json,subprocess
from pathlib import Path
from importlib import import_module
root=Path.cwd();r=root/'work/v303-bringup'
sys.path.insert(0,str(root/'src/UniXNU-thor/thor'))
import os_patch as op
adb='/opt/homebrew/bin/adb'; serial=os.environ['THOR_SERIAL']; t=op.PhoneTarget(adb,serial)
assert subprocess.check_output([adb,'-s',serial,'get-state']).strip()==b'recovery'
assert t.shell('getprop ro.product.device')=='thor' and t.shell('readlink -f /dev/block/by-name/userdata')=='/dev/block/sda36'
assert t.shell('ls -A /sys/class/block/sda36/holders')=='dm-7' and not t.shell('ls -A /sys/class/block/dm-7/holders')
m={l.split()[2] for l in t.shell('cat /proc/self/mountinfo').splitlines()}
assert all(t.shell('cat /sys/class/block/'+n+'/dev') not in m for n in ['sda36','dm-7'])
def stat():return {n:list(map(int,t.shell('cat /sys/class/block/'+n+'/stat').split())) for n in ['sda36','dm-7']}
before=stat(); boot=t.shell('cat /proc/sys/kernel/random/boot_id')
reference=root/'work/v288-bringup/loader-window.img'
assert reference.stat().st_size==t.window_bytes==0x198000000
base=r/'os-v302-physical.img'
if not base.exists():
 subprocess.run(['cp','-c',str(reference),str(base)],check=True)
assert base.stat().st_size==reference.stat().st_size
with base.open('rb') as f: existing_hash=hashlib.file_digest(f,'sha256').hexdigest()
# Compute on the device in fixed-size extents, avoiding Android/USB limits on a single multi-GiB transfer.
diff=0
with open(base,'r+b') as f:
 chunk=64*1024*1024
 for pos in range(0,t.window_bytes,chunk):
  length=min(chunk,t.window_bytes-pos)
  f.seek(pos);old=f.read(length)
  start=(t.device_offset+pos)//4096
  remote=t.shell(f'dd if=/dev/block/sda36 bs=4096 skip={start} count={length//4096} status=none | sha256sum',timeout=90).split()[0]
  if hashlib.sha256(old).hexdigest()!=remote:
   b=b''.join(t.read(pos+i,min(8*1024*1024,length-i)) for i in range(0,length,8*1024*1024))
   assert len(b)==length and hashlib.sha256(b).hexdigest()==remote
   for i in range(0,length,4096):
    if old[i:i+4096]!=b[i:i+4096]:
     f.seek(pos+i);f.write(b[i:i+4096]);diff+=1
  if pos%(512*1024*1024)==0: print(f'{pos//1048576} MiB compared; changed blocks {diff}',flush=True)
 f.flush();os.fsync(f.fileno())
after=stat();assert t.shell('cat /proc/sys/kernel/random/boot_id')==boot
for n in before:assert all(before[n][i]==after[n][i] for i in (4,5,6,7,11,12,13,14))
with open(base,'rb') as f: digest=hashlib.file_digest(f,'sha256')
rec=dict(device='thor',mode='recovery',base=t.device_offset,bytes=t.window_bytes,sha256=digest.hexdigest(),different_blocks_from_reference=diff,zero_device_writes=True,boot=boot)
(r/'baseline.json').write_text(json.dumps(rec,indent=2)+'\n');print(rec)
