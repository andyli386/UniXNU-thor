from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
baseline=p.parent/'v221-unified'
d=Path('device/drivers/PongAdreno/submit')
def code(source,a,b):
    start=source.index(a)
    return source[start:source.index(b,start)]
for name,root in [('baseline',baseline),('candidate',p)]:
    s=(root/d/'NativeAdrenoUserClient.cpp').read_text()
    v=(baseline/d/'NativeAdrenoVm.cpp').read_text()
    h=(baseline/d/'NativeAdrenoMemory.h').read_text()
    t=(p/'check.cpp.in').read_text()
    t=t.replace('    FLAGS',code(h,'    bool explicitSync() const','    bool pooled()'))
    t=t.replace('SYNC\n',code(s,'IOReturn NativeAdrenoUserClient::syncHostRange(', '    *reply=result;return kIOReturnSuccess;')+'    *reply=result;return kIOReturnSuccess;\n}\n')
    t=t.replace('VM\n',code(v,'IOReturn NativeAdrenoVm::publishMapped(', 'IOReturn NativeAdrenoVm::sampleWord('))
    src=p/(name+'-host-sync-test.cpp');src.write_text(t)
    prog=p/(name+'-host-sync-test')
    subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','-I',str(baseline/d),str(src),'-o',str(prog)],check=True)
    subprocess.run([str(prog),name],check=True)
