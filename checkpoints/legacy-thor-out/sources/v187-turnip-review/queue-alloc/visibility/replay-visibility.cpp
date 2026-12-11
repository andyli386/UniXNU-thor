// Exercise the real visibility-buffer replacement block with mock driver-owned BOs.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
enum VkResult { VK_SUCCESS=0, VK_ERROR_OUT_OF_DEVICE_MEMORY=-2 };
enum {TU_BO_ALLOC_INTERNAL_RESOURCE};
#define MAX2(x,y) std::max(x,y)
struct tu_bo {bool owned;};
struct Device {unsigned vis_stream_size,vis_stream_count;int vis_stream_mtx;tu_bo* vis_stream_bo;struct {int base;} vk;};
static bool failAlloc;static unsigned frees,allocations;static tu_bo replacement;
static void mtx_lock(int *m){assert(!*m);++*m;}
static void mtx_unlock(int *m){assert(*m==1);--*m;}
static void tu_bo_finish(Device *d,tu_bo *bo){assert(d->vis_stream_mtx && bo->owned);bo->owned=false;++frees;}
static VkResult tu_bo_init_new(Device *d,int*,tu_bo **out,uint64_t bytes,unsigned,const char*){
 assert(d->vis_stream_mtx && bytes);++allocations;
 if (failAlloc) return VK_ERROR_OUT_OF_DEVICE_MEMORY;
 replacement.owned=true;*out=&replacement;return VK_SUCCESS;
}
static VkResult reserve(Device *dev,uint32_t max_size,uint32_t min_vis_stream_count){
 tu_bo *bo=nullptr;unsigned vis_stream_count=0;VkResult result=VK_SUCCESS;
 #include "visibility.inc"
 // Only inspect publication here. No memory operation depends on the resource.
 return VK_SUCCESS;
}
int main(int argc,char**argv){
 assert(argc==2);const bool patched=std::strcmp(argv[1],"patched")==0;
 Device empty{0,0,0,nullptr,{}};
 failAlloc=true;
 auto empty_rc=reserve(&empty,80,2);
 assert(empty_rc==VK_ERROR_OUT_OF_DEVICE_MEMORY && empty.vis_stream_bo==nullptr && !empty.vis_stream_mtx && frees==0 && allocations==1);
 assert(empty.vis_stream_size==(patched?0u:80u) && empty.vis_stream_count==(patched?0u:2u));
 failAlloc=false;
 assert(reserve(&empty,80,2)==VK_SUCCESS && empty.vis_stream_bo==&replacement && replacement.owned && allocations==2 && frees==0);
 printf("%s empty failure result=%d, next allocation success, lock_depth=%d\n",argv[1],empty_rc,empty.vis_stream_mtx);
 allocations=frees=0;replacement={};
 tu_bo old{true};Device d{64,1,0,&old,{}};
 failAlloc=true;
 const auto rc=reserve(&d,80,2);
 printf("%s replacement failure: result=%d old_owned=%d bytes=%u count=%u frees=%u calls=%u lock_depth=%d\n",argv[1],rc,old.owned,d.vis_stream_size,d.vis_stream_count,frees,allocations,d.vis_stream_mtx);
 assert(!d.vis_stream_mtx && allocations==1);
 if (!patched) {assert(rc==VK_SUCCESS && !old.owned && frees==1 && d.vis_stream_size==80 && d.vis_stream_count==2);return 0;}
 assert(rc==VK_ERROR_OUT_OF_DEVICE_MEMORY && old.owned && frees==0 && d.vis_stream_bo==&old && d.vis_stream_size==64 && d.vis_stream_count==1);
 assert(reserve(&d,64,1)==VK_SUCCESS && allocations==1 && frees==0);
 failAlloc=false;
 assert(reserve(&d,80,2)==VK_SUCCESS && allocations==2 && frees==1 && !old.owned && d.vis_stream_bo==&replacement && d.vis_stream_size==80 && d.vis_stream_count==2 && !d.vis_stream_mtx);
 assert(reserve(&d,70,1)==VK_SUCCESS && allocations==2 && frees==1);
 puts("PASS old size reuses retained BO after failure, retry publishes one new BO and releases old once");
}
