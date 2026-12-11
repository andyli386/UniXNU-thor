#!/usr/bin/env python3
"""Compile the deployed Turnip release, sweep and cache functions with scripted I/O."""
import hashlib
import pathlib
import shutil
import subprocess
import tempfile

review = pathlib.Path(__file__).resolve().parent
bundle = review.parent / "v162-gpu-minimal"
payload = review / "control/libvulkan_freedreno.dylib"
assert hashlib.sha256(payload.read_bytes()).hexdigest() == "a5ebbbafde5cc5e133fe21cac989dc804eb7f6f25b6ba014a1efda14fc4ba2dc"
original = bundle / "src/tu_knl_darwin.cc"
patch = review / "0001-retry-deferred-bofree-timeouts.patch"

def function(source, name):
    start = source.index("static VkResult\n" + name + "(")
    return source[start:source.index("\n}", start) + 2]

stubs = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <initializer_list>
#include <IOKit/IOReturn.h>
using VkResult=int;
constexpr int VK_SUCCESS=0,VK_NOT_READY=1,VK_TIMEOUT=2,VK_ERROR_DEVICE_LOST=-4;
enum {NativeAdrenoMethodBoFree=4,NativeAdrenoMethodBoCpuUnmap=22};
struct NativeAdrenoAbiBoFree {uint64_t handle;};
struct NativeAdrenoAbiBoCpuUnmap {uint64_t handle;uint32_t token;};
struct tu_device {int vk;};
struct darwin_retired_bo {
    uint64_t handle,iova,size;
    void *mapping;
    uint32_t token,fence;
    bool cacheable;
};
struct darwin_cached_bo : darwin_retired_bo {};
struct darwin_retire_state {
    int failure=VK_SUCCESS;
    unsigned count=0,capacity=4,head=0,reaped=0,cache_count=0;
    uint64_t cache_bytes=0;
    darwin_retired_bo entries[4]{};
    darwin_cached_bo cache[4]{};
    struct {unsigned evictions=0;} cache_stats;
};
using mach_vm_address_t=uint64_t;
static struct {unsigned conn;} dw{};
static std::deque<int> freeResults;
static int cpuResult=KERN_SUCCESS,viewResult=KERN_SUCCESS;
static unsigned releases,unmaps,viewUnmaps,returnedIovas,losses;
static unsigned mach_task_self(){return 0;}
static int IOConnectUnmapMemory64(unsigned,unsigned,unsigned,mach_vm_address_t){
    ++viewUnmaps;return viewResult;
}
static int dw_call(unsigned m,const void*,size_t,void*,size_t){
    if(m==NativeAdrenoMethodBoCpuUnmap){++unmaps;return cpuResult;}
    assert(m==NativeAdrenoMethodBoFree && !freeResults.empty());++releases;
    const int status=freeResults.front();freeResults.pop_front();return status;
}
static int vk_device_set_lost(int*,const char*,int){++losses;return VK_ERROR_DEVICE_LOST;}
static void darwin_free_iova(tu_device*,uint64_t,uint64_t){++returnedIovas;}
static VkResult dw_wait_fence_raw(tu_device*,uint32_t,uint64_t){return VK_SUCCESS;}
static bool darwin_cache_put(tu_device*,darwin_retire_state*,const darwin_retired_bo*){return false;}
static void reset(std::initializer_list<int> steps){
    freeResults=steps;cpuResult=viewResult=KERN_SUCCESS;
    releases=unmaps=viewUnmaps=returnedIovas=losses=0;
}
static darwin_retired_bo sample(){
    return {13,0x80000,4096,reinterpret_cast<void*>(0x10000),27,42,false};
}
static void seed(darwin_retire_state &r){r={};r.entries[0]=sample();r.count=1;}
'''
cases = r'''
int main(){
    tu_device dev{};darwin_retire_state r{};
    reset({kIOReturnTimeout,KERN_SUCCESS});seed(r);
    int first=darwin_reap_locked(&dev,&r);
    if(!CANDIDATE){
        assert(first==VK_ERROR_DEVICE_LOST && r.failure==VK_ERROR_DEVICE_LOST);
        assert(darwin_reap_locked(&dev,&r)==VK_ERROR_DEVICE_LOST);
        assert(releases==1 && viewUnmaps==1 && unmaps==1 && returnedIovas==0 && losses==1);
        puts("CONTROL reproduces sticky device loss on drain timeout");return 0;
    }
    assert(first==VK_SUCCESS && r.failure==VK_SUCCESS && r.count==1);
    assert(r.entries[0].handle==13 && r.entries[0].iova==0x80000 && !r.entries[0].mapping && !r.entries[0].token);
    assert(viewUnmaps==1 && unmaps==1 && returnedIovas==0);
    assert(darwin_reap_locked(&dev,&r)==VK_SUCCESS && r.count==0 && r.reaped==1);
    assert(darwin_reap_locked(&dev,&r)==VK_SUCCESS && releases==2 && viewUnmaps==1 && unmaps==1 && returnedIovas==1 && losses==0);
    reset({kIOReturnBusy,kIOReturnTimeout,kIOReturnTimeout,KERN_SUCCESS});seed(r);
    for(int i=0;i<3;i++){assert(darwin_reap_locked(&dev,&r)==VK_SUCCESS && r.count==1 && !r.reaped && !returnedIovas);}
    assert(darwin_reap_locked(&dev,&r)==VK_SUCCESS && r.count==0 && r.reaped==1 && releases==4 && returnedIovas==1 && unmaps==1);
    for(int error:{kIOReturnIOError,kIOReturnNotReady,kIOReturnBadArgument}){
        reset({kIOReturnTimeout,error});seed(r);
        assert(darwin_reap_locked(&dev,&r)==VK_SUCCESS && r.count==1);
        assert(darwin_reap_locked(&dev,&r)==VK_ERROR_DEVICE_LOST && r.failure==VK_ERROR_DEVICE_LOST);
        assert(darwin_reap_locked(&dev,&r)==VK_ERROR_DEVICE_LOST && losses==1 && releases==2 && !returnedIovas);
    }
    reset({});seed(r);cpuResult=kIOReturnTimeout;
    assert(darwin_reap_locked(&dev,&r)==VK_ERROR_DEVICE_LOST && losses==1 && releases==0 && !returnedIovas);
    reset({});seed(r);viewResult=kIOReturnTimeout;
    assert(darwin_reap_locked(&dev,&r)==VK_ERROR_DEVICE_LOST && losses==1 && releases==0 && unmaps==0);
    reset({kIOReturnTimeout,KERN_SUCCESS});r={};r.cache_count=1;r.cache_bytes=4096;r.cache[0]={sample()};
    assert(darwin_cache_evict(&dev,&r,0)==VK_NOT_READY && r.cache_count==1 && r.cache_bytes==4096 && !r.cache_stats.evictions);
    assert(darwin_cache_evict(&dev,&r,0)==VK_SUCCESS && !r.cache_count && !r.cache_bytes && r.cache_stats.evictions==1);
    assert(releases==2 && viewUnmaps==1 && unmaps==1 && returnedIovas==1 && !losses);
    puts("CANDIDATE passed Timeout -> success, repeat/Busy -> success, timeout -> fatal/closed/invalid, CPU failure, cache eviction and exactly-once release");
}
'''
with tempfile.TemporaryDirectory(prefix="v200-bofree-regression-") as tmp:
    temp=pathlib.Path(tmp)
    source=temp/"src/freedreno/vulkan/tu_knl_darwin.cc"
    source.parent.mkdir(parents=True)
    shutil.copyfile(original, source)
    for candidate in (0, 1):
        if candidate:
            subprocess.run(["git","apply","--check",str(patch)],cwd=temp,check=True)
            subprocess.run(["git","apply",str(patch)],cwd=temp,check=True)
        contents=source.read_text()
        actual = review / ("candidate" if candidate else "control") / "tu_knl_darwin.cc"
        assert source.read_bytes()==actual.read_bytes()
        parts=[function(contents, name) for name in ("darwin_release_native", "darwin_cache_evict", "darwin_reap_locked")]
        harness=temp/"contract.cc"; exe=temp/"contract"
        harness.write_text(stubs+"\n"+"\n".join(parts)+"\n"+cases)
        subprocess.run(["/usr/bin/clang++","-arch","arm64","-std=c++17","-Werror","-Wall","-Wextra","-fsanitize=address,undefined",f"-DCANDIDATE={candidate}",str(harness),"-o",str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
