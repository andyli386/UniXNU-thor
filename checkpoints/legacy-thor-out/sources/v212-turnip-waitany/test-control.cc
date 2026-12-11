#include <atomic>
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>
#include <pthread.h>
#include <sys/resource.h>
#include <unistd.h>
using namespace std::chrono;
using VkResult=int;
using kern_return_t=int;using IOReturn=int;
using mach_vm_size_t=uint64_t;using mach_vm_address_t=uint64_t;
#include <IOKit/IOReturn.h>
#include <mach/kern_return.h>
#include "../v209-metal-display/device/drivers/PongAdreno/submit/NativeAdrenoABI.h"
const int VK_SUCCESS=0,VK_TIMEOUT=2,VK_ERROR_MEMORY_MAP_FAILED=-5,VK_ERROR_DEVICE_LOST=-4;
const int kIOMapAnywhere=1,kIOMapWriteCombineCache=2,DW_TUNNEL_MAGIC=17;
struct tu_bo{uint32_t darwin_handle=1,darwin_token=0;uint64_t size=4096;void *map=nullptr;bool never_unmap=false;};
struct vk_device{};
struct tu_device{vk_device vk;pthread_mutex_t submit_mutex=PTHREAD_MUTEX_INITIALIZER;pthread_cond_t timeline_cond=PTHREAD_COND_INITIALIZER;};
struct vk_sync{};
enum vk_sync_wait_flags {VK_SYNC_WAIT_PENDING=1,VK_SYNC_WAIT_ANY=2};
struct vk_sync_wait{vk_sync* sync;};
enum sync_state {DARWIN_SYNC_UNSIGNALED,DARWIN_SYNC_FENCE,DARWIN_SYNC_SIGNALED};
struct vk_darwin_sync{vk_sync vk;sync_state state;uint32_t fence;};
#define container_of(ptr,t,field) ((t*)((char*)(ptr)-offsetof(t,field)))
#define MIN2(a,b) ((a)<(b)?(a):(b))
#define TU_RMV(...) (void)0
static uint64_t os_time_get_nano(){return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();}
static int mach_task_self(){return 1;}
static VkResult vk_errorf(tu_device*,int error,const char*,int){return error;}
static VkResult vk_device_set_lost(vk_device*,const char*,const char*,int){return VK_ERROR_DEVICE_LOST;}
struct Conn{pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;bool tunnel=false;uint32_t selector=99,conn=1;uint32_t inflight[8]{};unsigned inflight_count=0;} dw;
enum {kIPCLockNone,kIPCLockRead,kIPCLockWrite};
using IOExternalMethodArgumentsOpaque=struct IOExternalMethodArguments;
struct IOExternalMethodArguments{const void* in;size_t ins;void *out;size_t *out_bytes;};
struct IOUserClient{bool defaultLocking=true,defaultLockingSingleThreadExternalMethod=false,uc2022=false;pthread_rwlock_t rw=PTHREAD_RWLOCK_INITIALIZER;
 void ipcEnter(int l){if(l==kIPCLockRead)pthread_rwlock_rdlock(&rw);else if(l==kIPCLockWrite)pthread_rwlock_wrlock(&rw);}
 void ipcExit(int l){if(l!=kIPCLockNone)pthread_rwlock_unlock(&rw);}
 IOReturn callExternalMethod(uint32_t,IOExternalMethodArguments*);
 IOReturn externalMethod(uint32_t selector,IOExternalMethodArguments*,void * = nullptr,void * = nullptr,void * = nullptr);};
struct IOUserClient2022:IOUserClient{IOReturn externalMethod(uint32_t,IOExternalMethodArguments*){abort();}};
static IOUserClient uc;
static std::mutex fm;
static std::condition_variable cv;
static unsigned selected=0,failedFence=0; static int retireResult=VK_SUCCESS; static bool ready=false;
static int failure=0;
static std::atomic<bool> entered{false},map_wanted{false};
static std::atomic<int> calls{0},timedouts{0},completions{0},bo_leases{0};static uint64_t first_req=0;
static uint64_t signal_ns=0;
static const uint32_t target=10;
IOReturn
IOUserClient::callExternalMethod(uint32_t selector, IOExternalMethodArguments * args)
{
	IOReturn ret;

	ipcEnter(defaultLocking ? (defaultLockingSingleThreadExternalMethod ? kIPCLockWrite : kIPCLockRead) : kIPCLockNone);
	if (uc2022) {
		ret = ((IOUserClient2022 *) this)->externalMethod(selector, (IOExternalMethodArgumentsOpaque *) args);
	} else {
		ret = externalMethod(selector, args);
	}
	ipcExit(defaultLocking ? (defaultLockingSingleThreadExternalMethod ? kIPCLockWrite : kIPCLockRead) : kIPCLockNone);

	return ret;
}
IOReturn IOUserClient::externalMethod(uint32_t selector,IOExternalMethodArguments *args,void*,void*,void*){
 if(selector==NativeAdrenoMethodBoCpuMap){bo_leases++;static_cast<NativeAdrenoAbiBoCpuMapReply*>(args->out)->token=17;return 0;}
 if(selector==NativeAdrenoMethodBoCpuUnmap){bo_leases--;return 0;}
 assert(selector==NativeAdrenoMethodWaitFence);
 auto q=*static_cast<const NativeAdrenoAbiWaitFence*>(args->in);assert(q.fence==target || q.fence==target+1);
 std::unique_lock<std::mutex> l(fm);if(++calls==1)first_req=q.timeout_ns;entered=true;cv.notify_all();
 // The host event models a real, outstanding fence whose completion is externally signalled.
 // The kernel's own IRQ and millisecond fallback are not simulated as userspace IPC returns.
 if(!ready&&!failure&&q.timeout_ns)cv.wait_for(l,nanoseconds(q.timeout_ns),[]{return ready||failure;});
 if(failure && q.fence==failedFence)return failure;
 if(!ready || (selected && q.fence!=selected)){timedouts++;return kIOReturnTimeout;}return 0;
}
static kern_return_t IOConnectCallStructMethod(uint32_t conn,uint32_t sel,const void* in,size_t ins,void* out,size_t* n){
 assert(conn==dw.conn);IOExternalMethodArguments a{in,ins,out,n};return uc.callExternalMethod(sel,&a);
}
static kern_return_t IOConnectMapMemory64(uint32_t conn,uint32_t token,int task,mach_vm_address_t*address,mach_vm_size_t*length,uint32_t opt){
 assert(conn==dw.conn&&token==17&&bo_leases.load()>0);auto *client=&uc;map_wanted=true;
 client->ipcEnter(client->defaultLocking ? kIPCLockWrite : kIPCLockNone);
 *address=0x10000;*length=4096;
 client->ipcExit(client->defaultLocking ? kIPCLockWrite : kIPCLockNone);
 return 0;
}
static VkResult darwin_collect_retired(tu_device*){completions++;return retireResult;}

static VkResult
dw_status_to_vk(struct tu_device *dev, kern_return_t kr, const char *what)
{
   if (kr == KERN_SUCCESS)
      return VK_SUCCESS;
   if (kr == kIOReturnTimeout)
      return VK_TIMEOUT;
   return vk_device_set_lost(&dev->vk, "%s failed: 0x%x", what, kr);
}
static kern_return_t
dw_call(uint32_t method, const void *in, size_t in_size, void *out,
        size_t out_size)
{
   size_t out_bytes = out_size;
   if (!dw.tunnel)
      return IOConnectCallStructMethod(dw.conn, method, in, in_size, out_size ? out : NULL,
                                       out_size ? &out_bytes : NULL);
   uint8_t buffer[8 + sizeof(NativeAdrenoAbiSubmitBatch)];
   if (in_size > sizeof(NativeAdrenoAbiSubmitBatch))
      return kIOReturnBadArgument;
   const uint32_t header[2] = {DW_TUNNEL_MAGIC, method};
   memcpy(buffer, header, sizeof(header));
   if (in_size)
      memcpy(buffer + sizeof(header), in, in_size);
   return IOConnectCallStructMethod(dw.conn, dw.selector, buffer, sizeof(header) + in_size, out_size ? out : NULL,
                                    out_size ? &out_bytes : NULL);
}
static VkResult
darwin_bo_map(struct tu_device *dev, struct tu_bo *bo, void *placed_addr)
{
   NativeAdrenoAbiBoCpuMap req = {.handle = bo->darwin_handle};
   NativeAdrenoAbiBoCpuMapReply reply = {};
   kern_return_t kr = dw_call(NativeAdrenoMethodBoCpuMap, &req, sizeof(req), &reply, sizeof(reply));
   if (kr != KERN_SUCCESS)
      return vk_errorf(dev, VK_ERROR_MEMORY_MAP_FAILED, "BoCpuMap failed: 0x%x", kr);

   mach_vm_address_t address = (mach_vm_address_t)(uintptr_t)placed_addr;
   mach_vm_size_t length = 0;
   /* IOUserClient::mapClientMemory64 takes the cache mode from THESE flags, not from the descriptor the driver returns, so a plain
    * kIOMapAnywhere would give a cached mapping of memory the GPU reads non-cacheable. Write combine is Normal non-cacheable: the
    * GPU sees CPU writes after a barrier, and memcpy/unaligned stores stay legal (device-memory mappings fault on those). */
   // Pong's qualified ABI1 BOs are write-combined. Its Params flag 2 means
   // SubmitBatch, whereas newer upstream uses 2 for OwnedCoherent; those
   // meanings cannot be mixed when compiling against this board's header.
   uint32_t options = (placed_addr ? 0 : kIOMapAnywhere) | kIOMapWriteCombineCache;
   kr = IOConnectMapMemory64(dw.conn, reply.token, mach_task_self(), &address, &length, options);
   if (kr != KERN_SUCCESS || !address || length < bo->size) {
      NativeAdrenoAbiBoCpuUnmap undo = {.handle = bo->darwin_handle, .token = reply.token};
      dw_call(NativeAdrenoMethodBoCpuUnmap, &undo, sizeof(undo), NULL, 0);
      return vk_errorf(dev, VK_ERROR_MEMORY_MAP_FAILED, "IOConnectMapMemory64 failed: 0x%x", kr);
   }

   bo->map = (void *)(uintptr_t)address;
   bo->darwin_token = reply.token;
   /* The mapping belongs to the kernel descriptor; tu_bo_unmap() must not munmap() it. It goes away in bo_finish. */
   bo->never_unmap = true;
   TU_RMV(bo_map, dev, bo);
   return VK_SUCCESS;
}

static VkResult
dw_wait_fence_raw(struct tu_device *dev, uint32_t fence, uint64_t abs_timeout_ns)
{
   for (;;) {
      uint64_t now = os_time_get_nano();
      /* The rest of the wait, at most 100 ms a call: the kernel sleeps between fence interrupts until the fence or the
       * timeout. One 1 ms slice a call made a frame's wait several IOKit calls (i553: 258682 waits in 166 s, 97 % timed out). */
      uint64_t slice = 100000000; /* 100 ms */
      if (abs_timeout_ns != UINT64_MAX)
         slice = abs_timeout_ns > now ? MIN2(abs_timeout_ns - now, slice) : 0;
      NativeAdrenoAbiWaitFence req = {.fence = fence, .timeout_ns = slice};
      kern_return_t kr = dw_call(NativeAdrenoMethodWaitFence, &req, sizeof(req), NULL, 0);
      if (kr == KERN_SUCCESS) {
         /* A real observation of this shared-ring fence retires every older
          * fence of this connection. Leaving them at inflight[0] makes an
          * admission Busy wait on an already-completed fence in a hot loop.
          * Serial-number arithmetic is safe for this at-most-eight list. */
         pthread_mutex_lock(&dw.lock);
         unsigned done = 0;
         while (done < dw.inflight_count &&
                (int32_t)(dw.inflight[done] - fence) <= 0)
            ++done;
         if (done) {
            dw.inflight_count -= done;
            memmove(dw.inflight, dw.inflight + done,
                    dw.inflight_count * sizeof(dw.inflight[0]));
         }
         pthread_mutex_unlock(&dw.lock);
         return VK_SUCCESS;
      }
      if (kr != kIOReturnTimeout)
         return dw_status_to_vk(dev, kr, "wait fence");
      if (slice == 0)
         return VK_TIMEOUT;
      if (abs_timeout_ns != UINT64_MAX && os_time_get_nano() >= abs_timeout_ns)
         return VK_TIMEOUT;
   }
}
static VkResult
dw_wait_fence_locked_free(struct tu_device *dev, uint32_t fence, uint64_t abs_timeout_ns)
{
   VkResult result = dw_wait_fence_raw(dev, fence, abs_timeout_ns);
   /* Fence observation is also a retirement opportunity, so a quiet application
    * need not allocate another BO to release completed deferred storage. */
   return result == VK_SUCCESS ? darwin_collect_retired(dev) : result;
}
static VkResult
darwin_sync_wait(struct tu_device *device, struct vk_darwin_sync *s, uint64_t abs_timeout_ns)
{
   if (s->state == DARWIN_SYNC_UNSIGNALED) {
      /* Wait for the sync to resolve to a submission first (no wait-before-signal support in the kernel). */
      if (abs_timeout_ns == 0)
         return VK_TIMEOUT;

      pthread_mutex_lock(&device->submit_mutex);
      /* os_time_get_nano() is monotonic but Darwin condition variables wait on the realtime clock. */
      struct timespec abstime;
      {
         uint64_t now = os_time_get_nano();
         uint64_t relative = abs_timeout_ns > now ? abs_timeout_ns - now : 0;
         clock_gettime(CLOCK_REALTIME, &abstime);
         uint64_t nsec = (uint64_t)abstime.tv_nsec + relative % 1000000000ull;
         abstime.tv_sec += relative / 1000000000ull + nsec / 1000000000ull;
         abstime.tv_nsec = nsec % 1000000000ull;
      }
      while (s->state == DARWIN_SYNC_UNSIGNALED) {
         int ret;
         if (abs_timeout_ns == UINT64_MAX)
            ret = pthread_cond_wait(&device->timeline_cond, &device->submit_mutex);
         else
            ret = pthread_cond_timedwait(&device->timeline_cond, &device->submit_mutex, &abstime);
         if (ret != 0) {
            assert(ret == ETIMEDOUT);
            pthread_mutex_unlock(&device->submit_mutex);
            return VK_TIMEOUT;
         }
      }
      pthread_mutex_unlock(&device->submit_mutex);
   }

   switch (s->state) {
   case DARWIN_SYNC_SIGNALED:
      return VK_SUCCESS;
   case DARWIN_SYNC_FENCE:
      return dw_wait_fence_locked_free(device, s->fence, abs_timeout_ns);
   default:
      return VK_TIMEOUT;
   }
}
static VkResult
vk_darwin_sync_wait_many(struct vk_device *_device, uint32_t wait_count,
                         const struct vk_sync_wait *waits,
                         enum vk_sync_wait_flags wait_flags, uint64_t abs_timeout_ns)
{
   struct tu_device *device = container_of(_device, struct tu_device, vk);

   if (wait_flags & VK_SYNC_WAIT_PENDING)
      return VK_SUCCESS;

   if (wait_flags & VK_SYNC_WAIT_ANY) {
      /* Poll every sync in turn until one is done or the deadline passes. */
      for (;;) {
         for (uint32_t i = 0; i < wait_count; i++) {
            struct vk_darwin_sync *s = container_of(waits[i].sync, struct vk_darwin_sync, vk);
            if (darwin_sync_wait(device, s, 0) == VK_SUCCESS ||
                (s->state == DARWIN_SYNC_FENCE &&
                 dw_wait_fence_locked_free(device, s->fence, 0) == VK_SUCCESS))
               return VK_SUCCESS;
         }
         if (abs_timeout_ns != UINT64_MAX && os_time_get_nano() >= abs_timeout_ns)
            return VK_TIMEOUT;
         usleep(200);
      }
   }

   for (uint32_t i = 0; i < wait_count; i++) {
      struct vk_darwin_sync *s = container_of(waits[i].sync, struct vk_darwin_sync, vk);
      VkResult result = darwin_sync_wait(device, s, abs_timeout_ns);
      if (result != VK_SUCCESS)
         return result;
   }
   return VK_SUCCESS;
}
int main(int argc,char **argv) {
    assert(argc==2);
    const char *name=argv[1];
    tu_device device;
    vk_darwin_sync a{{},DARWIN_SYNC_FENCE,target}, b{{},DARWIN_SYNC_FENCE,target+1};
    vk_sync_wait waits[]={{&a.vk},{&b.vk}};
    enum vk_sync_wait_flags flags=VK_SYNC_WAIT_ANY;
    uint64_t deadline=0;
    if(!strcmp(name,"later-ready") || !strcmp(name,"all-later-ready")) {
        selected=target+1;
        ready=true;
    } else if(!strcmp(name,"device-lost") || !strcmp(name,"lost-second")
            || !strcmp(name,"infinite-loss") || !strcmp(name,"finite-loss")) {
        failedFence=!strcmp(name,"lost-second") ? target+1 : target;
        failure=KERN_ABORTED;
        if(!strcmp(name,"infinite-loss")) deadline=UINT64_MAX;
        if(!strcmp(name,"finite-loss")) deadline=os_time_get_nano()+8000000;
    } else if(!strcmp(name,"signaled-after-unsent")) {
        a.state=DARWIN_SYNC_UNSIGNALED;
        b.state=DARWIN_SYNC_SIGNALED;
    } else if(!strcmp(name,"drain-error")) {
        selected=target;
        ready=true;
        retireResult=-1;
    } else if(!strcmp(name,"pending")) {
        flags=static_cast<vk_sync_wait_flags>(VK_SYNC_WAIT_ANY|VK_SYNC_WAIT_PENDING);
    } else if(!strcmp(name,"async-success")) {
        deadline=os_time_get_nano()+1000000000;
    } else if(strcmp(name,"poll-timeout")) {
        return 2;
    }
    if(!strcmp(name,"all-later-ready"))
        flags=static_cast<vk_sync_wait_flags>(0);
    std::thread signal;
    if(!strcmp(name,"async-success"))
        signal=std::thread([]{
            while(!entered.load()) std::this_thread::yield();
            std::lock_guard<std::mutex> lock(fm);
            selected=target+1;
            ready=true;
        });
    dw.inflight[0]=target;
    dw.inflight[1]=target+1;
    dw.inflight[2]=target+2;
    dw.inflight_count=3;
    auto before=os_time_get_nano();
    VkResult result=vk_darwin_sync_wait_many(&device.vk,2,waits,flags,deadline);
    if(signal.joinable()) signal.join();
    printf("%d %d %d %u %llu\n",int(result),calls.load(),completions.load(),
           dw.inflight_count,(unsigned long long)(os_time_get_nano()-before));
}
