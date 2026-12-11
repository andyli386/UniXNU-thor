from pathlib import Path
import re,subprocess
p=Path(__file__).parent.resolve()
base=p.parent/'v211-cpu-demand/device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp'
def fn(s,start):
 a=s.index(start);return s[a:s.index('\n}',a)+2]
for tag,source in [('baseline',base),('candidate',p/'NativeAdrenoPublish.cpp')]:
 s=source.read_text()
 view=re.search(r'struct View \{[^}]*\};',s).group()
 get=fn(s,'IOReturn AGXDeviceUserClient::clientMemoryForType(')
 # Only the standard BO branch is exercised here. Non-BO selectors use different IOKit APIs.
 a=get.index('    // Root-only snapshots');b=get.index('    native_adreno_view_diag[0]',a)
 baseline_get=fn(base.read_text(),'IOReturn AGXDeviceUserClient::clientMemoryForType(')
 assert get[:b]==baseline_get[:baseline_get.index('    native_adreno_view_diag[0]')]
 get=get[:a]+get[b:]
 both=fn(s,'IOReturn AGXDeviceUserClient::dropViews(')+'\n'+get
 unit=p/(tag+'.cc')
 unit.write_text((p/'fixture.cpp.in').read_text().replace('// VIEW TYPE',view).replace('// REAL ROUTINES',both))
 define='-DCANDIDATE='+str(int(tag=='candidate'))
 cmd=['xcrun','clang++','-arch','arm64','-std=c++17',define,'-Wall','-Wextra','-Werror',str(unit)]
 subprocess.run([*cmd,'-O1','-fsanitize=address,undefined','-o',str(p/(tag+'-san'))],check=True)
 with (p/(tag+'-tests.log')).open('w') as f:
  subprocess.run([str(p/(tag+'-san'))],check=True,stdout=f,stderr=subprocess.STDOUT)
 subprocess.run([*cmd,'-O2','-o',str(p/(tag+'-bench'))],check=True)
 with (p/(tag+'-timing.txt')).open('w') as f:
  subprocess.run([str(p/(tag+'-bench')),'--bench'],check=True,stdout=f)
