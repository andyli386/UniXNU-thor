#ifndef THOR_FOCUS_FOLLOWUP_H
#define THOR_FOCUS_FOLLOWUP_H
#include <stdbool.h>
#include <stdint.h>

enum { focus_pid_bits=17, focus_pid_mask=(1u<<focus_pid_bits)-1 };
enum { focus_half_second=7, focus_two_seconds=8 };
struct focus_target { uint64_t at; unsigned pid; bool confirmed; };
struct focus_followup { uint64_t state; unsigned next; };

/* The same notify state carries event and PID atomically. Thor XNU's PID_MAX
 * is 99999. An exact microsecond event fits through 4.46 years of uptime. */
static uint64_t focus_word(const struct focus_target *f) {
    if (!f->at || f->at>(UINT64_MAX>>focus_pid_bits) || f->pid>focus_pid_mask) return 0;
    return (f->at<<focus_pid_bits)|f->pid;
}
static bool focus_target_update(struct focus_target *f,uint64_t at,unsigned pid,int foreground) {
    if (!pid || pid>focus_pid_mask || !at || at<=f->at || at>(UINT64_MAX>>focus_pid_bits)) return false;
    if (!foreground) {
        if (pid!=f->pid) return false;
        *f=(struct focus_target){.at=at};
    } else {
        if (f->pid==pid && (foreground<0 || f->confirmed)) return false;
        *f=(struct focus_target){.at=at,.pid=pid,.confirmed=foreground>0};
    }
    return true;
}
/* Consume each scheduled time once. A late wake captures only the window it
 * actually observed. A superseding focus or matching exit cancels old work. */
static unsigned focus_due(struct focus_followup *f,uint64_t retained,uint64_t now) {
    if (retained>f->state) {
        f->state=retained;
        f->next=(retained&focus_pid_mask)?focus_half_second:0;
    }
    if (!f->next) return 0;
    uint64_t event=f->state>>focus_pid_bits;
    if (now<event) return 0;
    uint64_t age=now-event;
    if (age>4000000) { f->next=0; return 0; }
    if (age>=2000000) { f->next=0; return focus_two_seconds; }
    if (f->next==focus_half_second && age>=500000) {
        f->next=focus_two_seconds;
        return focus_half_second;
    }
    return 0;
}
#endif
