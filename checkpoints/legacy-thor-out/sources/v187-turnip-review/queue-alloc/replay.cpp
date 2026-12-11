// Replay the complete production queue_submit body; lower-level objects record ownership.
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
enum VkResult { VK_SUCCESS=0, VK_ERROR_OUT_OF_HOST_MEMORY=-1, VK_ERROR_OUT_OF_DEVICE_MEMORY=-2, VK_ERROR_DEVICE_LOST=-4 };
enum Stage { NORMAL,DYNAMIC,CREATE,VISIBILITY,LOWER };
struct Stats { int held,locks,unlocks,broadcasts,processed,finis,allocated,freed,created,destroyed,submits,signals; };
static Stats s{};
static Stage stage;
struct Mutex {};
struct Cond {};
static void pthread_mutex_lock(Mutex*) {assert(s.held==0);++s.held;++s.locks;}
static void pthread_mutex_unlock(Mutex*) {assert(s.held==1);--s.held;++s.unlocks;}
static void pthread_cond_broadcast(Cond*) {assert(!s.held);++s.broadcasts;}
struct util_dynarray {unsigned size;};
static void util_dynarray_fini(util_dynarray *a) {a->size=0;++s.finis;}
#define UTIL_DYNARRAY_INIT {}
#define MESA_TRACE_FUNC() ((void)0)
#define TU_DEBUG(x) false
#define FD_RD_DUMP(x) false
#define util_dynarray_foreach(a,Type,name) for(Type *name=nullptr; false;)
enum DumpSection {RD_CHIP_ID,RD_CMD,RD_GPUADDR,RD_BUFFER_CONTENTS,RD_CMDSTREAM_ADDR};
struct tu_bo {uint64_t iova; unsigned size; bool dump; char* map;};
struct tu_cs_entry {tu_bo* bo; unsigned offset,size;};
struct tu_cs {tu_cs_entry *entries;unsigned entry_count;};
struct tu_cmd_buffer;
struct Autotune {tu_cs *on_submit(tu_cmd_buffer**,unsigned){return nullptr;}};
struct fd_rd_output {};
struct Phys {struct {uint64_t chip_id;} dev_id;};
struct tu_device {
 int trace_context;
 tu_cs_entry *perfcntrs_pass_cs_entries;
 Mutex submit_mutex; Cond timeline_cond;
 Autotune *autotune;
 fd_rd_output rd_output; unsigned submit_count;
 struct {int current_frame,alloc;} vk;
 Phys *physical_device;
 int bo_mutex,device_idx;
};
struct tu_cmd_buffer {int vk,trace;tu_cs cs;tu_device *device;};
struct vk_queue {};
struct tu_queue {vk_queue vk;tu_device *device;unsigned fence,msm_queue_id;};
#define list_entry(p,Type,member) reinterpret_cast<Type*>(reinterpret_cast<char*>(p)-offsetof(Type,member))
struct vk_queue_submit {unsigned buffer_bind_count,image_bind_count,image_opaque_bind_count,perf_pass_index,command_buffer_count,wait_count,signal_count;tu_cmd_buffer **command_buffers;int *waits,*signals;};
struct CopyData {tu_cs cs;int trace;};
struct tu_u_trace_submission_data {CopyData *timestamp_copy_data;unsigned submission_id,fence,cmd_buffer_count,last_buffer_with_tracepoints;tu_queue *queue;int **trace_per_cmd_buffer;};
static bool u_trace_should_process(int*){return false;}
static bool u_trace_has_points(int*){return false;}
static void u_trace_context_process(int*,bool){assert(!s.held);++s.processed;}
static void u_trace_flush(int*,void*,int,bool){}
static VkResult queue_submit_sparse(vk_queue*,vk_queue_submit*){std::abort();}
static void tu_dbg_log_gmem_load_store_skips(tu_device*){}
static VkResult tu_insert_dynamic_cmdbufs(tu_device*,tu_cmd_buffer*** bufs,unsigned* count){
 assert(s.held==1 && *count==1);
 if (stage==DYNAMIC) return VK_ERROR_OUT_OF_HOST_MEMORY;
 auto allocated=static_cast<tu_cmd_buffer**>(std::malloc(sizeof(tu_cmd_buffer*)));
 assert(allocated);*allocated=**bufs;*bufs=allocated;++s.allocated;
 return VK_SUCCESS;
}
static void vk_free(int*,void *p){std::free(p);++s.freed;}
static void* tu_submit_create(tu_device*){
 assert(s.held);if (stage==CREATE) return nullptr;++s.created;return static_cast<void*>(&stage);
}
static void tu_submit_finish(tu_device*,void* p){assert(p==&stage);++s.destroyed;}
static VkResult resolve_vis_stream_patchpoints(tu_queue*,void*,util_dynarray *a,tu_cmd_buffer**,unsigned){
 ++a->size;return stage==VISIBILITY? VK_ERROR_OUT_OF_DEVICE_MEMORY:VK_SUCCESS;
}
static VkResult resolve_cb_control_patchpoints(tu_queue*,void*,util_dynarray*,tu_cmd_buffer**,unsigned){return VK_SUCCESS;}
static void tu_u_trace_submission_data_create(tu_device*,tu_cmd_buffer**,unsigned,tu_u_trace_submission_data**){std::abort();}
template<class... T> static void tu_frame_event(T...){}
static void submit_add_entries(tu_device*,void*,util_dynarray*,tu_cs_entry*,unsigned){}
template<class... T> static bool fd_rd_output_begin(T...){return false;}
template<class... T> static void fd_rd_output_write_section(T...){}
static void fd_rd_output_end(fd_rd_output*){}
static void mtx_lock(int*){}
static void mtx_unlock(int*){}
static void tu_bo_map(tu_device*,tu_bo*,void*){}
static VkResult tu_queue_wait_fence(tu_queue*,unsigned,uint64_t){std::abort();}
template<class... T> static void mesa_loge(T...){}
static VkResult tu_queue_submit(tu_queue*,void*,int*,unsigned,int*,unsigned n,tu_u_trace_submission_data*){
 assert(s.held==1);++s.submits;
 if (stage==LOWER) return VK_ERROR_DEVICE_LOST;
 s.signals+=n;return VK_SUCCESS;
}
static void tu_debug_bos_print_stats(tu_device*){}
#include "queue.inc"
int main(int argc,char **argv){
 assert(argc==2);
 const bool patched=std::strcmp(argv[1],"patched")==0;
 const char* names[]={"success","dynamic-allocation","submit-allocation","visibility-allocation","native-reject"};
 const VkResult results[]={VK_SUCCESS,VK_ERROR_OUT_OF_HOST_MEMORY,VK_ERROR_OUT_OF_HOST_MEMORY,VK_ERROR_OUT_OF_DEVICE_MEMORY,VK_ERROR_DEVICE_LOST};
 for(int i=0;i<5;++i){
  s={};stage=static_cast<Stage>(i);
  Autotune tuning;tu_device dev{};dev.autotune=&tuning;tu_queue queue{{},&dev,0,0};
  tu_cmd_buffer cmd{};cmd.device=&dev;auto *ptr=&cmd;
  vk_queue_submit req{};req.command_buffers=&ptr;req.command_buffer_count=1;req.signal_count=1;
  const auto result=queue_submit(&queue.vk,&req);const bool leak=!patched && (i==DYNAMIC || i==CREATE || i==VISIBILITY);
  assert(result==(!patched && i==CREATE?VK_SUCCESS:results[i]));
  assert(s.held==int(leak) && s.locks==1 && s.unlocks==1-int(leak));
  assert(s.created==s.destroyed && s.allocated==s.freed);
  assert(s.signals==(i==NORMAL) && s.broadcasts==(i==NORMAL) && s.processed==(i==NORMAL));
  assert(s.finis==int(!leak));assert(s.submits==int(i==NORMAL || i==LOWER));
  printf("%s %-22s result=%d lock_depth=%d unlocks=%d signals=%d cleanup_dump=%d submit=%d/%d cmdbufs=%d/%d",
        argv[1],names[i],int(result),s.held,s.unlocks,s.signals,s.finis,s.destroyed,s.created,s.freed,s.allocated);
  if (!s.held){
    stage=NORMAL;const auto before=s;
    assert(queue_submit(&queue.vk,&req)==VK_SUCCESS);
    assert(!s.held && s.locks==before.locks+1 && s.unlocks==before.unlocks+1 && s.signals==before.signals+1);
    assert(s.created==s.destroyed && s.allocated==s.freed);std::puts(" next=success");
  } else std::puts(" next=lock-still-owned");
 }
}
