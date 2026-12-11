from pathlib import Path
import itertools,json,re,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
src=root/'device/drivers/PongAdreno'
work=root/'build-tree/.cache/xnu-work/bsd/kern'
def body(path,signature):
    s=path.read_text()
    start=s.index(signature)
    return s[start:s.index('\n}',start)+2]
func=body(src/'PongAdrenoNativeGlue.cpp','bool PongAdrenoPublishClient(')
mode=body(src/'ThorSoftwareDisplayPolicy.h','static inline int pongThorSoftwareDisplay(')
assert (src/'ThorSoftwareDisplayPolicy.h').read_bytes()==(work/'ThorSoftwareDisplayPolicy.h').read_bytes()
scan=body(src/'PongAdrenoScanout.cpp','extern "C" void pong_scanout_initialize(')
assert scan.index('if (pongThorSoftwareDisplay()) return;')<scan.index('PE_parse_boot_argn("pong_gpu_scanout"')<scan.index('IOMemoryDescriptor::withPhysicalAddress')
pool=body(work/'kern_exec.c','thor_stage_metal_pool_trial(proc_t p)')
assert pool.index('if (pongThorSoftwareDisplay())')<pool.index('return;')<pool.index('vfs_context_current()')<pool.index('thor_metal_pool_ready')
assert 'thor_metal_pool_ready, __ATOMIC_ACQUIRE' in body(work/'kern_exec.c','thor_metal_pool_exec(struct image_params')
glue=body(src/'PongAdrenoNativeGlue.cpp','bool PongAdrenoConfigureService(')
assert 'PongMetal22H374Enabled' in glue
actual=src/'PongAdrenoCp.cpp'
assert 'PongAdrenoPublishClient(&gpu->backend)' in actual.read_text()
code=r'''
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
static const char *board; static int software,metal; static bool healthy,failraw;static int rawCalls,metalCalls,configCalls;
static bool PE_parse_boot_argn(const char *k,void *p,size_t n){
 if(!strcmp(k,"arp0")){if(!board)return false;snprintf((char*)p,n,"%s",board);return true;}
 int val=!strcmp(k,"pong_metal")?metal:software;
 if(val<0)return false;
 assert(n==sizeof(unsigned));memcpy(p,&val,n);return true;
}
MODE
struct PongCpBackend { int vm,submit,ring,clock,timer,info,output_bits; bool healthy() const {return ::healthy;} };
using IOReturn=int; static PongCpBackend *backend;
template<typename... A> static int native_adreno_publish(A...){++rawCalls;return failraw;}
static int native_adreno_published_service(){return 0;}
static bool PongAdrenoConfigureService(int){++configCalls;return true;}
static int PongAdrenoPublishMetalAccelerator(){++metalCalls;return 0;}
template<typename... A>static void IOLog(A...){}
static void pong_ramoops_diagnostic_write(const char *,int){}
FUNC
int main(){
 unsigned cases=0;
 for(const char *b: {static_cast<const char*>(nullptr),"pong","thors","thor"})
 for(int sw: {-1,0,1,2})for(int m:{-1,0,1})for(bool h:{false,true})for(bool f:{false,true}){
  board=b;software=sw;metal=m;healthy=h;failraw=f;backend=nullptr;rawCalls=metalCalls=configCalls=0;
  bool priv=b&&!strcmp(b,"thor")&&sw==1;
  assert(!!pongThorSoftwareDisplay()==priv);PongCpBackend p{};
  const bool result=PongAdrenoPublishClient(&p);
  assert(result==(h&&(priv||!f))); assert(backend==(h?&p:nullptr));
  assert(rawCalls==int(h&&!priv));assert(configCalls==int(h&&!priv&&!f));
  assert(metalCalls==int(h&&!priv&&!f&&m==1));
  if(h)assert(!PongAdrenoPublishClient(&p));
  ++cases;
 }
 printf("%u software policy / device-health / publication cases passed\n",cases);
}
'''.replace('MODE',mode).replace('FUNC',func).replace('#include <cassert>','#include <cassert>\n#include <initializer_list>')
with tempfile.TemporaryDirectory() as td:
    d=Path(td);(d/'check.cpp').write_text(code)
    subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-fsanitize=undefined,address',str(d/'check.cpp'),'-o',str(d/'test')],check=True)
    subprocess.run([d/'test'],check=True)
print('Verified scanout and runtime staging exit before allocation or publication')
