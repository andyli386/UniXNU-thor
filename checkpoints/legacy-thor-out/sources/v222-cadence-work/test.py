from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
s=(p/'device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp').read_text()
a=s.index('static constexpr size_t kRenderSpareBytes')
b=s.index('#if PONG_GUEST_22H374\nextern "C" uint32_t pong_adreno_irq_generation',a)
(p/'spare.inc').write_text(s[a:b])
old=(p.parent/'v219-spare-work/check.cpp').read_text()
old=old.replace('#include <vector>','#include <vector>\n#include <cstring>\n#include <set>')
old=old.replace('bool prewarm_pending=false,demand_spare=true;', 'bool prewarm_pending=false,demand_spare=true,spare_yielded_to_demand=false;')
old=old.replace('static void reportRenderSpareRequest(bool,IOReturn){}','''static thread_local const char *worker="";
using thread_t=unsigned;
static constexpr int MAXTHREADNAMESIZE=64;
extern "C" void thread_get_thread_name(thread_t,char *name){std::snprintf(name,MAXTHREADNAMESIZE,"%s",worker);}
static thread_t current_thread(){return 1;}
static unsigned long long thread_tid(thread_t t){return t;}
static int proc_selfpid(){return 41;}
static std::atomic<int> stall{0};
static thread_local unsigned direct_error;
static std::atomic<unsigned> direct_calls{};''')
old=old.replace('assert(n==64u*1024*1024);p->id=++made;return 0;', '''assert(n);assert(!p->id);++direct_calls;
    if(stall.load()==1 && !strcmp(worker,"metal2vulkan-room")){
        stall=2;while(stall.load()==2)std::this_thread::yield();}
    if(direct_error)return direct_error;p->id=++made;return 0;''')
old=old.replace('if(takeRenderSpare(p))','if(takeRenderSpare(p,false)==RenderSpareClaim::Taken)')
old=old.replace(' // Simultaneous consumer and pressure reclaim', ''' // Each publication offers the first prepared descriptor to a non-room requester once.
 auto fresh=[&] {scheduleRenderSpare(0);fill();assert(slots()==1);return g.prepared_spares[0]->id;};
 auto get=[&](const char *who,unsigned &id,const char *client="backboardd",size_t bytes=kRenderSpareBytes) {
    worker=who;Pages page{};auto ret=prepareRenderPages(bytes,client,page);
    id=page.id;if(id)++accepted;worker="";return ret;};
 unsigned id=0,other=0,room=0;
 unsigned warm=fresh();auto calls=direct_calls.load();
 assert(!get("metal2vulkan-room",room) && room!=warm && slots()==1);
 assert(!get("real-creator",other) && other==warm && !slots() && direct_calls==calls+1);
 warm=fresh();calls=direct_calls.load();
 assert(!get("metal2vulkan-room",id) && id!=warm && slots()==1);
 assert(!get("metal2vulkan-room",id) && id==warm && !slots() && direct_calls==calls+1);
 warm=fresh();calls=direct_calls.load();vm_page_free_count=vm_page_free_target+2*(kRenderSpareBytes/page_size);
 assert(!get("metal2vulkan-room",id) && id==warm && !slots() && direct_calls==calls);
 vm_page_free_count=1000000;
 warm=fresh();calls=direct_calls.load();direct_error=99;
 assert(!get("metal2vulkan-room",id) && id==warm && !slots() && direct_calls==calls+1);
 direct_error=0;
 warm=fresh();
 assert(!get("metal2vulkan-room",id,"other-process") && id!=warm && slots()==1);
 assert(!get("metal2vulkan-room",id,"backboardd",1024*1024) && id!=warm && slots()==1);
 assert(!get("metal2vulkan-room-extra",id) && id==warm && !slots());
 // Reclaim may retire the retained descriptor while a speculative wire is underway.
 for(unsigned cycle=0;cycle<120;cycle++){
    warm=fresh();stall=1;unsigned stat=999;unsigned owned=0;
    std::thread bg([&]{direct_error=cycle%2?13:0;stat=get("metal2vulkan-room",owned);});
    while(stall.load()!=2)std::this_thread::yield();
    if(cycle%3==0) {
        vm_page_free_count=vm_page_free_target;reclaimDemandSpare(nullptr,nullptr);vm_page_free_count=1000000;
    } else {assert(!get("demand",other) && other==warm);}
    stall=3;bg.join();
    assert(!slots() && stat==(cycle%2?13:0));
    if(stat)assert(!owned);else assert(owned && owned!=warm);
    stall=0;
 }
 puts("PASS actual prepareRenderPages: room/demand ordering, one background courtesy per descriptor, pressure, direct failure fallback, exact thread/client/size and 120 in-flight wire/take/reclaim interleavings");
 // Simultaneous consumer and pressure reclaim''')
old=old.replace('for(auto&e:g.prepared_spares){NativeAdrenoMemory::discardSystem(e);delete e;e=nullptr;}', '''auto legacy_calls=direct_calls.load();
 for(unsigned i=0;i<4;i++){unsigned got=0;assert(!get("metal2vulkan-room",got)&&got);}
 assert(direct_calls==legacy_calls);''')
(p/'check.cpp').write_text(old)
for name,flags in [('normal',[]),('no-touch',['-DNO_TOUCH','-Wl,-undefined,dynamic_lookup'])]:
 subprocess.run(['clang++','-std=c++17','-O2','-g','-fsanitize=address,undefined',*flags,str(p/'check.cpp'),'-o',str(p/name)],check=True)
 subprocess.run([str(p/name)],check=True)
