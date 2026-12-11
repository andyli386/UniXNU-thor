from pathlib import Path
import subprocess
d=Path(__file__).resolve().parent;base=d.parent/'v212-integrated/device/drivers/PongAdreno/submit'
p='NativeAdrenoUserClient.cpp'
def method(path, name):
    s=path.read_text();a=s.index('IOReturn NativeAdrenoUserClient::syncHostBatch(')
    m=s[a:s.index('\n}',a)+2]
    return m.replace('NativeAdrenoUserClient::syncHostBatch','Client::'+name)
src=(d/'fixture.cpp.in').read_text().replace('// ACTUAL_METHODS',method(base/p,'baseline')+'\n'+method(d/p,'candidate'))
(d/'paired.cpp').write_text(src)
for name,opts,args in [('asan',['-O1','-fsanitize=address,undefined'],[]),('timing',['-O2'],['bench']),('timing-size',['-Os'],['bench'])]:
    subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17',*opts,'paired.cpp','-o',name],cwd=d,check=True)
    with (d/(name+'.log')).open('w') as f:subprocess.run([str(d/name),*args],check=True,stdout=f)
