from pathlib import Path
import subprocess,argparse,resource
p=Path(__file__).resolve().parent
pack=p.parent/'v224-unified/device/drivers/PongAdreno/submit'
cdir=p/'device/drivers/PongAdreno/submit'
a=argparse.ArgumentParser();a.add_argument('mode',choices=('baseline','candidate'));mode=a.parse_args().mode
pub=((pack if mode=='baseline' else cdir)/'NativeAdrenoPublish.cpp').read_text()
u=((pack if mode=='baseline' else cdir)/'NativeAdrenoUserClient.cpp').read_text()
m=(pack/'NativeAdrenoMemory.cpp').read_text()
def section(s,a,b):return s[s.index(a):s.index(b,s.index(a))]
x=(p/'concurrent.in.cpp').read_text()
values=dict(STAGE=section(m,'IOReturn NativeAdrenoMemory::releaseCloseDescriptorInto(','IOReturn NativeAdrenoMemory::holdForDevice('),
 BODY=section(u,'IOReturn NativeAdrenoUserClient::freeBo(','IOReturn NativeAdrenoUserClient::submit('),
 CLOSEMETHODS=section(u,'IOReturn NativeAdrenoUserClient::releaseAll(','NativeAdrenoMemory *NativeAdrenoUserClient::memoryForToken('),
 COUNTER=next(l for l in pub.splitlines() if ('unwiringImport_=false; //' in l or 'pendingImportUnwires_=0; //' in l)),
 CLOSEWAIT=section(pub,'    closeActive_=true;','    if(handoffOnly_ && handoffTask_)'),
 OFFER=next(l for l in pub.splitlines() if 'collectFreedPages(&freed,' in l),
 FINISH=section(pub,'        if(retiredImport) {','        NativeAdrenoMemory::discardSystem(&pages);'),
 COUNTNAME='unwiringImport_' if mode=='baseline' else 'pendingImportUnwires_')
for key,val in values.items():x=x.replace('@@'+key+'@@',val)
assert '@@' not in x
f=p/(mode+'.cpp');f.write_text(x)
exe=p/(mode+'-test')
subprocess.run(['xcrun','clang++','-std=c++20','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread',str(f),'-o',str(exe)],check=True)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
r=subprocess.run([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=45)
print(r.stdout,flush=True)
if mode=='baseline':
 assert r.returncode and 'ordinary overlapping import unwired under GPU gate' in r.stdout,(r.returncode,r.stdout)
 print('EXPECTED v224 assertion under lock')
else:
 assert r.returncode==0,r.returncode
