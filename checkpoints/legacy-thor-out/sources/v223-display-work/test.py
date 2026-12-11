from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
d=p/'device/drivers/PongAdreno/submit'
u=(d/'NativeAdrenoUserClient.cpp').read_text()
m=(d/'NativeAdrenoMemory.cpp').read_text()
pub=(d/'NativeAdrenoPublish.cpp').read_text()
body=u[u.index('IOReturn NativeAdrenoUserClient::freeBo('):u.index('IOReturn NativeAdrenoUserClient::submit(')]
stage=m[m.index('IOReturn NativeAdrenoMemory::releaseCloseDescriptorInto('):m.index('IOReturn NativeAdrenoMemory::holdForDevice(')]
finish=pub[pub.index('        if(retiredImport) {'):pub.index('        NativeAdrenoMemory::discardSystem(&pages);')]
close=pub[pub.index('    closeActive_=true;'):pub.index('    if(handoffOnly_ && handoffTask_)',pub.index('    closeActive_=true;'))]
source=(p/'fixture.in.cpp').read_text().replace('@@BODY@@',body).replace('@@STAGE@@',stage).replace('@@FINISH@@',finish).replace('@@CLOSE@@',close)
exe=p/'check';(p/'check.generated.cpp').write_text(source)
subprocess.run(['xcrun','clang++','-std=c++20','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread',str(p/'check.generated.cpp'),'-o',str(exe)],check=True)
subprocess.run([str(exe)],check=True)
