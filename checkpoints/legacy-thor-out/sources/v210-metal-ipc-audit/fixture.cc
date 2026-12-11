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
static bool ready=false;
static int failure=0;
static std::atomic<bool> entered{false},map_wanted{false};
static std::atomic<int> calls{0},timedouts{0},completions{0},bo_leases{0};static uint64_t first_req=0;
static uint64_t signal_ns=0;
static const uint32_t target=10;
// CALL_METHOD
IOReturn IOUserClient::externalMethod(uint32_t selector,IOExternalMethodArguments *args,void*,void*,void*){
 if(selector==NativeAdrenoMethodBoCpuMap){bo_leases++;static_cast<NativeAdrenoAbiBoCpuMapReply*>(args->out)->token=17;return 0;}
 if(selector==NativeAdrenoMethodBoCpuUnmap){bo_leases--;return 0;}
 assert(selector==NativeAdrenoMethodWaitFence);
 auto q=*static_cast<const NativeAdrenoAbiWaitFence*>(args->in);assert(q.fence==target);
 std::unique_lock<std::mutex> l(fm);if(++calls==1)first_req=q.timeout_ns;entered=true;cv.notify_all();
 // The host event models a real, outstanding fence whose completion is externally signalled.
 // The kernel's own IRQ and millisecond fallback are not simulated as userspace IPC returns.
 if(!ready&&!failure&&q.timeout_ns)cv.wait_for(l,nanoseconds(q.timeout_ns),[]{return ready||failure;});
 if(failure)return failure;
 if(!ready){timedouts++;return kIOReturnTimeout;}return 0;
}
static kern_return_t IOConnectCallStructMethod(uint32_t conn,uint32_t sel,const void* in,size_t ins,void* out,size_t* n){
 assert(conn==dw.conn);IOExternalMethodArguments a{in,ins,out,n};return uc.callExternalMethod(sel,&a);
}
static kern_return_t IOConnectMapMemory64(uint32_t conn,uint32_t token,int task,mach_vm_address_t*address,mach_vm_size_t*length,uint32_t opt){
 assert(conn==dw.conn&&token==17&&bo_leases.load()>0);auto *client=&uc;map_wanted=true;
 // MAP_LOCK
 *address=0x10000;*length=4096;
 // MAP_UNLOCK
 return 0;
}
static VkResult darwin_collect_retired(tu_device*){completions++;return VK_SUCCESS;}
