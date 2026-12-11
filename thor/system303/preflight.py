import os
from pathlib import Path
import json,sys
r=Path('work/v303-bringup');sys.path.insert(0,'src/UniXNU-thor/thor')
import os_patch
t=os_patch.PhoneTarget('/opt/homebrew/bin/adb',os.environ['THOR_SERIAL'])
rec=json.loads((r/'baseline.json').read_text());assert t.shell('cat /proc/sys/kernel/random/boot_id')==rec['boot']
assert (t.device_offset,t.window_bytes)==(rec['base'],rec['bytes'])
def counters():
 assert t.adb_run(['get-state']).stdout.strip()==b'recovery'
 holders=t.shell('ls -A /sys/class/block/sda36/holders');assert holders=='dm-7' and not t.shell('ls -A /sys/class/block/dm-7/holders')
 mount={l.split()[2] for l in t.shell('cat /proc/self/mountinfo').splitlines()}
 result={}
 for n in ('sda36','dm-7'):
  assert t.shell('cat /sys/class/block/'+n+'/dev') not in mount
  st=list(map(int,t.shell('cat /sys/class/block/'+n+'/stat').split()))
  result[n]=[st[i] for i in (4,5,6,7,11,12,13,14)]
 return result
before=counters();report=os_patch.apply('images/v303-system/dialer-install.bin',t,True)
assert before==counters() and report['already']==0 and report['records']==99 and report['written']==0
print('99 original blocks; zero device writes or discards. Battery tenths of a degree C:',t.shell('cat /sys/class/power_supply/battery/temp'))
