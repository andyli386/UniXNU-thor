static void reset(){std::lock_guard<std::mutex> l(fm);ready=false;failure=0;entered=false;map_wanted=false;calls=0;timedouts=0;completions=0;bo_leases=0;signal_ns=0;first_req=0;
 dw.inflight[0]=9;dw.inflight[1]=target;dw.inflight[2]=target+1;dw.inflight_count=3;}
static void irq(int err=0){std::lock_guard<std::mutex> l(fm);if(err)failure=err;else ready=true;signal_ns=os_time_get_nano();cv.notify_all();}
static void started(){std::unique_lock<std::mutex> l(fm);assert(cv.wait_for(l,seconds(2),[]{return entered.load();}));}
static void spin_until(std::atomic<bool>&a){auto until=steady_clock::now()+seconds(2);while(!a){assert(steady_clock::now()<until);std::this_thread::yield();}}
static double thread_cpu_us(){struct timespec x{};clock_gettime(CLOCK_THREAD_CPUTIME_ID,&x);return x.tv_sec*1e6+x.tv_nsec/1000.;}
static void checksem(tu_device&d){
 vk_darwin_sync s{{},DARWIN_SYNC_FENCE,target};
 reset();assert(darwin_sync_wait(&d,&s,0)==VK_TIMEOUT&&calls==1&&first_req==0&&completions==0&&dw.inflight_count==3);
 reset();assert(darwin_sync_wait(&d,&s,os_time_get_nano()-1)==VK_TIMEOUT&&calls==1&&first_req==0&&completions==0);
 reset();irq();assert(darwin_sync_wait(&d,&s,0)==VK_SUCCESS&&calls==1&&first_req==0&&completions==1&&dw.inflight_count==1&&dw.inflight[0]==11);
 reset();irq(KERN_ABORTED);assert(darwin_sync_wait(&d,&s,UINT64_MAX)==VK_ERROR_DEVICE_LOST&&completions==0&&dw.inflight_count==3);
 reset();s.state=DARWIN_SYNC_SIGNALED;assert(darwin_sync_wait(&d,&s,0)==VK_SUCCESS&&calls==0&&completions==0);
 reset();s.state=DARWIN_SYNC_UNSIGNALED;assert(darwin_sync_wait(&d,&s,0)==VK_TIMEOUT&&calls==0);
 reset();auto t=os_time_get_nano();assert(darwin_sync_wait(&d,&s,t+7000000)==VK_TIMEOUT&&os_time_get_nano()>=t+7000000&&calls==0);
 reset();s.state=DARWIN_SYNC_FENCE;t=os_time_get_nano();assert(darwin_sync_wait(&d,&s,t+7000000)==VK_TIMEOUT&&os_time_get_nano()>=t+7000000&&completions==0);
 reset();std::thread aborting([&]{started();irq(KERN_ABORTED);});assert(darwin_sync_wait(&d,&s,UINT64_MAX)==VK_ERROR_DEVICE_LOST&&completions==0);aborting.join();
 reset();vk_sync_wait item{&s.vk};irq(KERN_ABORTED);t=os_time_get_nano();VkResult any=vk_darwin_sync_wait_many(&d.vk,1,&item,VK_SYNC_WAIT_ANY,t+4000000);
 printf("existing_wait_any_injected_kernel_failure VkResult=%d calls=%d elapsed_ns=%llu\n",any,calls.load(),(unsigned long long)(os_time_get_nano()-t));
 assert(any==VK_TIMEOUT&&calls>=2&&completions==0);
}
int main(){
 tu_device d;checksem(d);
 vk_darwin_sync s{{},DARWIN_SYNC_FENCE,target};
 for(int trial=0;trial<14;trial++){
  reset();const auto delay=milliseconds(trial<10?36:150);
  const bool map=trial<10;const bool infinite=trial%2==0;
  uint64_t wb=0,we=0,mb=0,me=0;double cpu=0;
  std::thread waiter([&]{double t=thread_cpu_us();wb=os_time_get_nano();assert(darwin_sync_wait(&d,&s,infinite?UINT64_MAX:wb+2000000000)==VK_SUCCESS);we=os_time_get_nano();cpu=thread_cpu_us()-t;});
  started();std::thread mapper;
  if(map){mapper=std::thread([&]{pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE,0);tu_bo bo;mb=os_time_get_nano();
     assert(darwin_bo_map(&d,&bo,nullptr)==VK_SUCCESS&&bo.never_unmap&&bo.darwin_token==17&&bo.map);me=os_time_get_nano();});spin_until(map_wanted);}
  std::this_thread::sleep_for(delay);irq();
  if(map)mapper.join();waiter.join();
  assert(we>=signal_ns&&completions==1&&dw.inflight_count==1&&dw.inflight[0]==target+1);
  printf("case=%s n=%d wait_ns=%llu map_ns=%llu map_before_irq=%d calls=%d timeouts=%d wait_thread_cpu_us=%.1f infinite=%d\n",map?"map":"no_map",trial,(unsigned long long)(we-wb),(unsigned long long)(me-mb),map&&me<signal_ns,calls.load(),timedouts.load(),cpu,infinite);
 }
 puts("fence, mapping, monotonic finite deadline, aborted RPC, completion accounting and no-wait checks passed");
}
