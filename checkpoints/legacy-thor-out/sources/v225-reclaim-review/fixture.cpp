#include <initializer_list>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstddef>
using thread_call_flags_t=unsigned;
using thread_call_flavor_t=unsigned;
using queue_head_t=char;
constexpr unsigned THREAD_CALL_ONCE=1,THREAD_CALL_RUNNING=2,THREAD_CALL_RESCHEDULE=4;
struct Call {unsigned tc_flags;struct {uint64_t deadline;}tc_pqlink;queue_head_t*tc_queue;unsigned tc_submit_count;};
struct Group {unsigned pending_count;queue_head_t pending_queue,delayed_queue;};
using thread_call_t=Call*;using thread_call_group_t=Group*;
static void thread_call_set_flavor(Call*,unsigned){}
static queue_head_t* thread_call_enqueue_deadline(Call*c,Group*g,unsigned,uint64_t d){auto *old=c->tc_queue;c->tc_queue=&g->delayed_queue;c->tc_pqlink.deadline=d;return old;}
/* REAL ENQUEUE */
int main(){
 for(unsigned flags:{0u,THREAD_CALL_ONCE}){
  Group g{};Call c{};c.tc_flags=flags|THREAD_CALL_RUNNING;
  for(unsigned i=0;i<256;i++){bool had=_delayed_call_enqueue(&c,&g,40000+i,0);assert(had==(i>0));}
  assert(c.tc_pqlink.deadline==40255);
  if(flags){assert(!c.tc_queue&&(c.tc_flags&THREAD_CALL_RESCHEDULE)&&c.tc_submit_count==0);}
  else{assert(c.tc_queue==&g.delayed_queue&&!(c.tc_flags&THREAD_CALL_RESCHEDULE)&&c.tc_submit_count==1);}
 }
 puts("PASS actual XNU enqueue: baseline permits scheduling while running; ONCE keeps exactly one reschedule until prior completion.");
}
