#ifndef THOR_TARGET_FOLLOWUP_H
#define THOR_TARGET_FOLLOWUP_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
enum { target_shift=18, target_pid_mask=131071, target_exec_bit=131072,
       target_focus_late=9, target_exec_early=10, target_exec_late=11 };
struct target_event { uint64_t word; };
struct target_schedule { uint64_t word; bool early, late; };
static bool target_name(const char *name,size_t n) {
    return (n==5 && !memcmp(name,"Music",5)) || (n==8 && !memcmp(name,"Podcasts",8)) ||
           (n==11 && !memcmp(name,"MobileTimer",11));
}
static bool target_update(struct target_event *t,uint64_t at,unsigned pid,bool selected,int stage) {
    if (!pid || pid>target_pid_mask || !at || at>(UINT64_MAX>>target_shift) ||
        at<=(t->word>>target_shift)) return false;
    unsigned prior=(unsigned)t->word&target_pid_mask;
    if (stage==0 && pid!=prior) return false; /* old process lost focus */
    if (stage<0 && !selected) return false;
    if (stage==0 || !selected) pid=0;
    if (!prior && !pid) return false;
    if (pid==prior && stage>0 && !(t->word&target_exec_bit)) return false;
    t->word=(at<<target_shift)|pid|(stage<0?target_exec_bit:0);
    return true;
}
static unsigned target_due(struct target_schedule *s,uint64_t word,uint64_t now,bool early_lane) {
    if (!word || word<s->word) return 0;
    if (word>s->word) {
        s->word=word;
        s->early=(word&target_pid_mask) && early_lane;
        s->late=(word&target_pid_mask) && !early_lane;
    }
    uint64_t at=word>>target_shift;
    if ((!s->early && !s->late) || now<at) return 0;
    uint64_t age=now-at;
    if (s->early) {
        s->early=false;
        return age<=2000000?target_exec_early:0;
    }
    if (age<7000000) return 0;
    s->late=false;
    if (age>10000000) return 0;
    return (word&target_exec_bit)?target_exec_late:target_focus_late;
}
#endif
