#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdarg>
#include <string>
#include <thread>
#include <vector>
static thread_local uint64_t tid=7;
static uint64_t thread_tid(uint64_t v){return v;}
static uint64_t current_thread(){return tid;}
static int proc_selfpid(){return int(tid)+32;}
static std::atomic<uint64_t> tick{1000000000};
static uint64_t mach_absolute_time(){return tick.fetch_add(1000);}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *n){*n=t;}
static std::string trace;
__attribute__((format(printf,1,2))) static void IOLog(const char *fmt,...) {
 char b[700];va_list args;va_start(args,fmt);vsnprintf(b,sizeof b,fmt,args);va_end(args);trace+=b;
}
#include "host-core.inc"
int main(){
 std::vector<ThorGpuCall*> active;
 for(tid=1;tid<=8;++tid)active.push_back(thorGpuEnter(0,6,100+tid));
 assert(thorGpuEnter(0,6,99)==nullptr);
 auto *ind=thorGpuEnter(1,17,0); assert(ind);
 thorGpuLeave(ind,0,983);
 pong_gpu_swipe_snapshot(tick+1000000,tick,105,2);
 assert(trace.find("inflight=8 active_pid=33 tid=1 method=6 fence=101")!=trace.npos);
 assert(trace.find("last_method=17 last_fence=983 status=0")!=trace.npos);
 assert(trace.find("dropped=1")!=trace.npos);
 for(auto *row:active)thorGpuLeave(row,0,0);
 std::atomic<unsigned> done{0}; std::vector<std::thread> workers;
 for(unsigned i=0;i<8;++i)workers.emplace_back([&,i]{
  tid=i+1;
  for(unsigned j=0;j<10000;++j){
   auto *r=thorGpuEnter(0,6,100+tid);
   if(r)thorGpuLeave(r,0,0);
  }
  done.fetch_add(1);
 });
 while(done.load()!=8)for(auto &r:gThorCalls[0]){
  ThorGpuCall s{}; if(!thorGpuRead(r,s))continue;
  assert(s.pid==s.tid+32 && s.fence==s.tid+100 && s.method==6);
  if(s.left)assert(s.left>=s.entered);
 }
 for(auto &t:workers)t.join();
 trace.clear();
 pong_gpu_swipe_snapshot(tick+1000000,tick,107,2);
 assert(trace.find("inflight=0")!=trace.npos);
 puts("PASS concurrent per-thread samples, saturation/drop, complete/reuse, fence/role, no torn snapshots");
}
