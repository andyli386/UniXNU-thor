#include <algorithm>
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <condition_variable>
#include <thread>
#include <vector>
using vm_size_t=size_t;
using IOLock=std::mutex;
using thread_call_t=int;
constexpr int SURFACE_KEPT=4, SURFACE_KEEP_FROM=4<<20, SURFACE_KEEP_MAX=32<<20,SURFACE_CLEAR_MS=40,kMillisecondScale=1;
static uint64_t now=1;static std::vector<uint64_t> arms;static std::vector<size_t> chunks;
static thread_local bool held=false;
static void IOLockLock(IOLock*m){assert(!held);m->lock();held=true;}
static void IOLockUnlock(IOLock*m){assert(held);held=false;m->unlock();}
static void clock_interval_to_deadline(unsigned t,int,uint64_t*d){*d=now+t;}
static void thread_call_enter_delayed(int,uint64_t d){assert(held);arms.push_back(d);}
static void IOLog(const char*,...){assert(!held);}
static void wipe(void*p,size_t n){assert(!held);chunks.push_back(n);memset(p,0,n);}
#define bzero wipe
struct IOBufferMemoryDescriptor {
 size_t n;std::vector<unsigned char>data;
 IOBufferMemoryDescriptor(size_t size):n(size),data(size+2,0xA7){}
 void* getBytesNoCopy(){return data.data()+1;}size_t getCapacity(){return n;}
 bool guards()const{return data.front()==0xA7&&data.back()==0xA7;}
 bool zero()const{return guards()&&std::all_of(data.begin()+1,data.end()-1,[](auto x){return x==0;});}
};
/* GLOBALS */
static void OSIncrementAtomic(unsigned*p){++*p;}
static unsigned surfaceKeptBytesLocked(){assert(held);return 0;}
/* CLEAR */
/* TAKE */
static void add(unsigned i,IOBufferMemoryDescriptor&d){assert(!gSurfaceKept[i].memory);gSurfaceKept[i]={};gSurfaceKept[i].memory=&d;gSurfaceKept[i].transferable=true;}
static size_t budget;static bool pauseAfter(void*){assert(!held);return budget--==0;}
static bool queued(void*){assert(!held);return true;}
int main(){
 IOLock lock;gSurfaceKeptLock=&lock;
 constexpr size_t chunk=512<<10; bool transfer=false;
 IOBufferMemoryDescriptor a((4<<20)+37),b(5<<20);
 add(0,a);add(1,b);
 MiniIOSurfaceClearKeptUntil(queued,nullptr);
 assert(chunks.empty()&&gSurfaceKept[0].clearedBytes==0&&!gSurfaceKept[0].busy);
 assert(arms.size()==1&&arms.back()==41);
 now=4;surfaceScheduleClear(40);surfaceScheduleClear(1000);assert(arms.size()==1);
 now=5;surfaceScheduleClear(5);assert(arms.size()==2&&arms.back()==10);
 budget=3;MiniIOSurfaceClearKeptUntil(pauseAfter,nullptr);
 assert(gSurfaceKept[0].clearedBytes==3*chunk&&!gSurfaceKept[0].clear&&gSurfaceKept[0].busy==false&&chunks.size()==3);
 assert(a.data[3*chunk]==0&&a.data[3*chunk+1]==0xA7&&a.guards());
 assert(surfaceMemory(a.n,true,&transfer)==&a&&transfer&&a.zero()&&chunks.back()==a.n-3*chunk);
 assert(!b.zero());MiniIOSurfaceClearKept();
 assert(b.zero()&&gSurfaceKept[1].clear);auto cnt=chunks.size();assert(surfaceMemory(b.n,false,&transfer)==&b&&chunks.size()==cnt);
 add(0,a);std::fill(a.data.begin()+1,a.data.end()-1,0xAA);budget=1;MiniIOSurfaceClearKeptUntil(pauseAfter,nullptr);
 auto old=chunks.size();MiniIOSurfaceClearKept();assert(chunks.size()==old+1&&chunks.back()==a.n-chunk&&a.zero());
 assert(surfaceMemory(a.n,true,&transfer)==&a&&a.zero());
 // Block the presenter between two chunks. Concurrent allocate and worker must skip the busy slot.
 struct Sync{std::mutex m;std::condition_variable cv;int calls=0;bool arrived=false,resume=false;} sync;
 auto wait=[](void*p){assert(!held);auto&s=*static_cast<Sync*>(p);if(++s.calls!=2)return false;std::unique_lock<std::mutex>l(s.m);s.arrived=true;s.cv.notify_one();s.cv.wait(l,[&]{return s.resume;});return true;};
 add(0,a);std::fill(a.data.begin()+1,a.data.end()-1,0xBB);
 std::thread presenter([&]{MiniIOSurfaceClearKeptUntil(wait,&sync);});
 {std::unique_lock<std::mutex>l(sync.m);sync.cv.wait(l,[&]{return sync.arrived;});}
 assert(surfaceMemory(a.n,false,&transfer)==nullptr);MiniIOSurfaceClearKept();
 {std::lock_guard<std::mutex>l(sync.m);sync.resume=true;}sync.cv.notify_one();presenter.join();
 assert(gSurfaceKept[0].clearedBytes==chunk&&!gSurfaceKept[0].busy);
 assert(surfaceMemory(a.n,false,&transfer)==&a&&a.zero());
 puts("PASS: queued-before-start, mid-clear preemption, guard bytes, exact tail, zero-on-reuse, clean hit, worker resume, exclusion, earliest-deadline scheduling");
}
