from pathlib import Path
import re,subprocess,hashlib,json
p=Path(__file__).resolve().parent
mesa=(p.parent/'v162-gpu-minimal/src/tu_knl_darwin.cc').read_text()
xnu=(p.parent/'v209-metal-display/build-tree/.cache/xnu-work/iokit/Kernel/IOUserClient.cpp').read_text()
def fn(text, start):
 a=text.index(start);b=text.index('\n}',a)+2;return text[a:b]
pieces={name:fn(mesa,sig) for name,sig in [
 ('status','static VkResult\ndw_status_to_vk('),('dw_call','static kern_return_t\ndw_call('),('wait','static VkResult\ndw_wait_fence_raw('),('reap_wait','static VkResult\ndw_wait_fence_locked_free('),('sync','static VkResult\ndarwin_sync_wait('),('map','static VkResult\ndarwin_bo_map('),('many','static VkResult\nvk_darwin_sync_wait_many(')]}
pieces['outer']=fn(xnu,'IOReturn\nIOUserClient::callExternalMethod(')
mapcall=fn(xnu,'kern_return_t\nis_io_connect_map_memory_into_task')
rw=re.findall(r'^\s*client->(ipc(?:Enter|Exit)\(client->defaultLocking \? kIPCLockWrite : kIPCLockNone\));',mapcall,re.M)
assert len(rw)==2
base=(p/'fixture.cc').read_text().replace('// CALL_METHOD',pieces['outer']).replace('// MAP_LOCK','client->'+rw[0]+';').replace('// MAP_UNLOCK','client->'+rw[1]+';')
base+='\n'+pieces['status']+'\n'+pieces['dw_call']+'\n'+pieces['map']+'\n'
tail=(p/'scenarios.cc').read_text()
for ms,ns in [(100,100000000),(2,2000000),(1,1000000)]:
 assert pieces['wait'].count('uint64_t slice = 100000000;')==1
 body=pieces['wait'].replace('uint64_t slice = 100000000;',f'uint64_t slice = {ns};')
 code='\n'.join([base,body,pieces['reap_wait'],pieces['sync'],pieces['many'],tail])
 name=p/f'probe{ms}.cc';name.write_text(code)
 subprocess.run(['xcrun','clang++','-O2','-std=c++17','-Wall','-Wextra','-Wno-unused-parameter',str(name),'-o',str(p/f'probe{ms}')],check=True)
(p/'fingerprints.json').write_text(json.dumps({k:hashlib.sha256(v.encode()).hexdigest() for k,v in pieces.items()},indent=2)+'\n')
