#ifndef THOR_SWIPE_WATCH_H
#define THOR_SWIPE_WATCH_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <errno.h>
#include "focus_followup.h"
#include "target_followup.h"

enum swipe_reason { SWIPE_ARMED=1, SWIPE_NO_PROGRESS=2, SWIPE_TELEMETRY_GAP=3, SWIPE_POST_SCANOUT=4, SWIPE_APP_TRANSITION=6, SWIPE_FOCUS_UPDATE=12, SWIPE_TARGET_UPDATE=13, SWIPE_TARGET_EXEC=14 };
struct swipe_down { uint64_t id, at, x, y; };
/* Consecutive equal sparse RGB samples of the exact full-screen source copy.
 * Samples may be far apart; neither equality nor absence is a stall signal. */
struct swipe_rgb_run {
    uint64_t fp, first_at, last_at;
    uint32_t first_swap, last_swap, count;
};
struct swipe_monitor {
    struct swipe_rgb_run rgb;
    struct swipe_down finger[16];
    uint64_t last_release, event, notified, motion_at, sample_at, swap, contact;
    uint64_t prior_sample, last_input, release_sample;
    uint64_t scan_at, frame, panel_at, enqueued, written, write_at, done_at, post_event;
    uint64_t app_at, app_published, app_pid;
    int app_foreground;
    struct focus_target focus;
    struct target_event target;
    char target_name[12];
    uint64_t target_exec_at[3];
    bool app_pending;
    char app_name[32];
    int dir;
    bool active, repeated, have_swap, reverse_sampled;
};
typedef void (*swipe_emit)(enum swipe_reason, const struct swipe_monitor *, uint64_t, void *);

static bool swipe_field(const char *line,const char *key,uint64_t *out)
{
    const char *v=strstr(line,key);
    if (!v) return false;
    v+=strlen(key);
    if (*v<'0'||*v>'9') return false;
    errno=0;
    char *end;
    unsigned long long n=strtoull(v,&end,10);
    if (errno || (*end && *end!=' ' && *end!='\r' && *end!='\n')) return false;
    *out=n;
    return true;
}
static void swipe_rgb_observe(struct swipe_rgb_run *r,const char *line,uint64_t done)
{
    uint64_t swap,points;
    if (done<=r->last_at || !swipe_field(line," swap=",&swap) || swap>UINT32_MAX ||
        !swipe_field(line," samples=",&points) || points!=23*11) return;
    const char *p=strstr(line," fp=");
    if (!p) return;
    p+=4;
    uint64_t fp=0;
    /* The producer emits exactly 16 hex digits, including a valid zero. */
    for (unsigned i=0;i<16;i++) {
        unsigned c=(unsigned char)*p++,v;
        if (c>='0' && c<='9') v=c-'0';
        else if (c>='a' && c<='f') v=c-'a'+10;
        else return;
        fp=(fp<<4)|v;
    }
    if (*p!=' ' && *p!='\r' && *p!='\n' && *p) return;
    if (r->count && (uint32_t)swap==r->last_swap) return;
    if (!r->count || fp!=r->fp) {
        r->fp=fp; r->first_at=done; r->first_swap=(uint32_t)swap; r->count=0;
    }
    r->last_at=done; r->last_swap=(uint32_t)swap;
    if (r->count<UINT32_MAX) ++r->count;
}
/* Keep the contact, event timestamp and baseline from the same release even
 * when several releases arrive during one console drain. */
static void swipe_arm_latest(struct swipe_monitor *s, uint64_t now, swipe_emit emit, void *arg)
{
    s->event=s->last_release;
    s->prior_sample=s->release_sample;
    s->notified=now;
    emit(SWIPE_ARMED,s,now,arg);
}
/* One immediate transition, then the latest pending transition every two
 * seconds. Console logging and hardware scanout keep their independent cadence. */
static void swipe_app_tick(struct swipe_monitor *s,uint64_t now,swipe_emit emit,void *arg)
{
    if (!s->app_pending || now<s->app_at || now<s->app_published ||
        (s->app_published && now-s->app_published<2000000)) return;
    s->app_pending=false;
    s->app_published=now;
    emit(SWIPE_APP_TRANSITION,s,now,arg);
}
static bool swipe_app_line(struct swipe_monitor *s,const char *line,swipe_emit emit,void *arg)
{
    const char *exec=strstr(line,"THOR TARGET EXEC V210: ");
    if (exec) {
        const char *name=strstr(exec," name=");
        uint64_t at,pid;
        if (!name || !swipe_field(exec," at_us=",&at) || !swipe_field(exec," pid=",&pid) ||
            !pid || pid>target_pid_mask) return true;
        name+=6;
        size_t n=strcspn(name,"\r\n");
        unsigned index=n==5?0:n==8?1:2;
        uint64_t last=s->target_exec_at[index];
        if (last && (at<=last || at-last<2000000)) return true;
        if (target_name(name,n) && target_update(&s->target,at,(unsigned)pid,true,-1)) {
            s->target_exec_at[index]=at;
            memcpy(s->target_name,name,n);
            s->target_name[n]=0;
            emit(SWIPE_TARGET_EXEC,s,at,arg);
        }
        return true;
    }
    const char *tag=strstr(line,"THOR APP ROLE V205: ");
    const char *launch=strstr(line,"PONG LAUNCH SCHED ARMED: ");
    if (!tag && !launch) return false;
    const char *name=tag?strstr(tag," name="):launch+strlen("PONG LAUNCH SCHED ARMED: ");
    uint64_t now,pid,fg=0;
    if (!name || !swipe_field(line,tag?" at_us=":" start_us=",&now) ||
        !swipe_field(line," pid=",&pid) || !pid || pid>INT32_MAX ||
        (tag && (!swipe_field(line," foreground=",&fg) || fg>1)) || now<=s->app_at) return true;
    if(tag) name+=6;
    size_t n=tag?strcspn(name,"\r\n"):strcspn(name," \r\n");
    if (n==0 || n>=sizeof(s->app_name)) return true;
    if (tag && target_update(&s->target,now,(unsigned)pid,target_name(name,n),(int)fg))
        emit(SWIPE_TARGET_UPDATE,s,now,arg);
    if (focus_target_update(&s->focus,now,(unsigned)pid,tag?(int)fg:-1))
        emit(SWIPE_FOCUS_UPDATE,s,now,arg);
    if (s->app_pending && s->app_pid==pid && s->app_foreground>=0 && !tag)
        return true; /* retain a confirmed role when launch and role are coalesced */
    for (size_t i=0;i<n;i++) {
        unsigned char c=(unsigned char)name[i];
        s->app_name[i]=c<32 || c>126 ? '?' : (char)c;
    }
    s->app_name[n]=0;
    s->app_pid=pid;
    s->app_foreground=tag?(int)fg:-1;
    s->app_at=now;
    s->app_pending=true;
    swipe_app_tick(s,now,emit,arg);
    return true;
}
static void swipe_line(struct swipe_monitor *s,const char *l,swipe_emit emit,void *arg)
{
    uint64_t now=0,swap=0;
    if (swipe_app_line(s,l,emit,arg)) return;
    bool gpu=strstr(l,"THOR GPU V183: owner=backboardd ")!=NULL;
    bool scanout=strstr(l,"THOR SCANOUT V187: ") && strstr(l," state=sampled ");
    if (gpu || scanout) {
        if (!swipe_field(l,gpu?" now_us=":" at_us=",&now) || !swipe_field(l," swap=",&swap)) return;
        if (scanout && now>s->scan_at) {
            uint64_t frame,written,enqueued;
            if (swipe_field(l," frame=",&frame) && swipe_field(l," written=",&written) &&
                swipe_field(l," enqueued=",&enqueued)) {
                if (s->scan_at && frame!=s->frame) s->panel_at=now;
                if (s->scan_at && written!=s->written) s->write_at=now;
                s->frame=frame; s->written=written; s->enqueued=enqueued; s->scan_at=now;
            }
        }
        if (s->sample_at && now<=s->sample_at) return;
        if (!s->have_swap || s->swap!=swap) s->motion_at=now;
        s->have_swap=true; s->swap=swap; s->sample_at=now;
        /* Save the first physical scanout after each selected swipe on the
         * producer alone. This requires neither notification nor thread stacks. */
        if (scanout && s->scan_at==now && s->active && s->event==s->last_release &&
            s->event && s->post_event!=s->event && now>=s->event) {
            s->post_event=s->event;
            emit(SWIPE_POST_SCANOUT,s,now,arg);
        }
        return;
    }
    const char *frame_receipt=strstr(l,"PONG TOUCH FRAME: ");
    if (frame_receipt || strstr(l,"PONG TOUCH FRAME GAP: ")) {
        if (swipe_field(l," done_us=",&now)) {
            if (now>s->done_at) s->done_at=now;
            if (frame_receipt) swipe_rgb_observe(&s->rgb,frame_receipt,now);
        }
        return;
    }
    uint64_t type,id,finger,x,y,sent;
    if (!strstr(l,"PONG INPUT[") || !strstr(l,"Pong Touch: edge ") ||
        !swipe_field(l," type=",&type) || !swipe_field(l," event_us=",&now) ||
        !swipe_field(l," contact=",&id) || !swipe_field(l," finger=",&finger) ||
        !swipe_field(l," x=",&x) || !swipe_field(l," y=",&y) ||
        !swipe_field(l," sent=",&sent) || sent!=1 || !id || finger>=16 ||
        x>65535 || y>65535) return;
    s->last_input=now;
    struct swipe_down *d=&s->finger[finger];
    if (type==1) { *d=(struct swipe_down){id,now,x,y}; return; }
    if (type!=3 || !d->id || d->id!=id) return;
    uint64_t down=d->at;
    int dx=(int)x-(int)d->x, dy=(int)y-(int)d->y;
    d->id=0;
    if (now<=down || now-down>1000000 || abs(dx)<8000 || abs(dx)<2*abs(dy)) return;
    int dir=dx>0?1:-1;
    if (now<=s->last_release) return;
    bool new_burst=!s->active || now-s->last_release>2000000;
    bool reversal=!new_burst && dir!=s->dir;
    s->dir=dir;
    s->last_release=now;
    s->release_sample=s->sample_at;
    s->contact=id;
    if (new_burst) {
        s->active=true;
        s->repeated=false;
        s->reverse_sampled=false;
        swipe_arm_latest(s,now,emit,arg);
    } else {
        s->repeated=true;
        if (reversal && !s->reverse_sampled) {
            s->reverse_sampled=true;
            swipe_arm_latest(s,now,emit,arg);
        }
    }
}
static void swipe_tick(struct swipe_monitor *s,uint64_t now,swipe_emit emit,void *arg)
{
    swipe_app_tick(s,now,emit,arg);
    if (!s->active || now<s->last_release || now<s->notified) return;
    /* For a sustained burst retain its latest release once every two seconds,
     * instead of taking a whole-process stack (and syncing it) on each input. */
    if (s->last_release>s->event && now-s->notified>=2000000 &&
        now-s->last_release<=2500000) {
        swipe_arm_latest(s,now,emit,arg);
        return;
    }
    if (now-s->last_release<2500000) return;
    if (now-s->last_release>6000000) {s->active=false; return;}
    s->event=s->last_release;
    s->prior_sample=s->release_sample;
    if (s->sample_at<=s->prior_sample || s->sample_at<s->event ||
        (now>=s->sample_at && now-s->sample_at>2000000)) {
        /* Both kernel observers stop when the post-touch window expires.
         * A drained write queue and an advancing panel after the final input
         * distinguish that idle window from losing all progress telemetry. */
        bool drained=s->scan_at>=s->last_release && s->panel_at>=s->last_release &&
                     (s->write_at>=s->last_release || s->done_at>=s->last_release) &&
                     s->enqueued==s->written;
        if (!drained) emit(SWIPE_TELEMETRY_GAP,s,now,arg);
        s->active=false;
    } else if (s->repeated && s->have_swap && s->last_release>=s->motion_at &&
               s->last_release>=s->write_at && s->last_release>=s->done_at &&
               s->sample_at>=s->last_release && now>=s->motion_at && now-s->motion_at>=2250000) {
        emit(SWIPE_NO_PROGRESS,s,now,arg);
        s->active=false;
    }
}
struct swipe_stream { char line[1200]; size_t used; bool skip; struct swipe_monitor watch; };
static void swipe_discontinuity(struct swipe_stream *s)
{
    memset(s,0,sizeof(*s));
    s->skip=true;
}
static void swipe_read_lines(struct swipe_stream *s,const char *p,size_t n,void (*receive)(const char *,void *),void *arg)
{
    for (size_t i=0;i<n;i++) {
        if (p[i]=='\n') {
            if (!s->skip) {s->line[s->used]=0;receive(s->line,arg);}
            s->used=0;s->skip=false;
        } else if (!s->skip) {
            if (s->used+1>=sizeof(s->line) || p[i]=='\0') {s->used=0;s->skip=true;}
            else s->line[s->used++]=p[i];
        }
    }
}
struct swipe_handler { struct swipe_monitor *watch; swipe_emit emit; void *arg; };
static void swipe_received(const char *line,void *arg) {
    struct swipe_handler *h=arg;
    swipe_line(h->watch,line,h->emit,h->arg);
}
static void swipe_bytes(struct swipe_stream *s,const char *p,size_t n,swipe_emit emit,void *arg) {
    struct swipe_handler h={&s->watch,emit,arg};
    swipe_read_lines(s,p,n,swipe_received,&h);
}
#endif
