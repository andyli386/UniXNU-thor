from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
t=(p/'test-turnip.in.cpp').read_text()
for label in ['control','candidate']:
 s=(p/label/'vk_sync_timeline.c').read_text()
 def body(name):
  start=s.index('static VkResult\n'+name+'(',s.index('vk_sync_timeline_complete_point_locked(') if name.endswith('gc_locked') else 0)
  return s[start:s.index('\n}',start)+2]
 methods=body('vk_sync_timeline_gc_locked')+'\n'+body('vk_sync_timeline_wait_locked')
 t=t.replace(label.upper()+'_METHODS',methods)
 exp='vk_sync_timeline_gc_locked(device, state, '
 sites=[k for k in s.splitlines() if exp in k]
 assert len(sites)==5
 if label=='candidate':assert sum('UINT64_MAX' in k for k in sites)==4 and sum('wait_value' in k for k in sites)==1
(p/'test-turnip.cpp').write_text(t)
subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test-turnip.cpp'),'-o',str(p/'test-turnip')],check=True)
subprocess.run([str(p/'test-turnip')],check=True)
