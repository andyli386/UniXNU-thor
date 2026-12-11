"""Check native dyld path override behavior with same-named host-ABI test libraries."""
from pathlib import Path
import tempfile,os,subprocess,json
out=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='turnip-lookup-') as temp:
 root=Path(temp)
 for name,mark in [('stock',1),('trial',2)]:
  slot=root/name;slot.mkdir()
  source=slot/'which.c';source.write_text('int turnip_marker(void){return '+str(mark)+';}\n')
  subprocess.run(['xcrun','clang','-dynamiclib','-Wl,-install_name,@rpath/libvulkan_freedreno.dylib',str(source),'-o',str(slot/'libvulkan_freedreno.dylib')],check=True)
 p=root/'probe.c';p.write_text('''#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char**argv) {
  void *h=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL); if(!h)return 2;
  int(*mark)(void)=dlsym(h,"turnip_marker");Dl_info info;
  if(!mark||!dladdr(mark,&info))return 3;
  printf("%d %s",mark(),info.dli_fname);return 0;
}''')
 exe=root/'probe';subprocess.run(['xcrun','clang',str(p),'-o',str(exe)],check=True)
 result={}
 for trial in [False,True]:
  env=os.environ.copy();env.pop('DYLD_LIBRARY_PATH',None)
  if trial:env['DYLD_LIBRARY_PATH']=str(root/'trial')
  actual=subprocess.check_output([str(exe),str(root/'stock/libvulkan_freedreno.dylib')],env=env,text=True)
  want='trial' if trial else 'stock'
  number,path=actual.split(' ',1)
  assert int(number)==1+int(trial) and Path(path).samefile(root/want/'libvulkan_freedreno.dylib')
  result[want]={'marker':int(number),'dladdr_suffix':'/'+want+'/libvulkan_freedreno.dylib'}
 result['scope']='macOS arm64 dyld; real iOS selection requires target process loaded image evidence'
 (out/'lookup-host.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
