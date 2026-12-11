#ifndef THOR_SWIPE_WATCH_H
#define THOR_SWIPE_WATCH_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <errno.h>

enum swipe_reason { SWIPE_ARMED=1, SWIPE_NO_PROGRESS=2, SWIPE_TELEMETRY_GAP=3 };
struct swipe_down { uint64_t id, at, x, y; };
struct swipe_monitor {
    struct swipe_down finger[16];
    uint64_t last_release, event, notified, motion_at, sample_at, swap, contact;
    uint64_t prior_sample, last_input;
    int dir;
    bool active, repeated, have_swap;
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
static void swipe_line(struct swipe_monitor *s,const char *l,swipe_emit emit,void *arg)
{
    uint64_t now=0,swap=0;
    if (strstr(l,"THOR GPU V183: owner=backboardd ") &&
        swipe_field(l," now_us=",&now) && swipe_field(l," swap=",&swap)) {
        if (s->sample_at && now<=s->sample_at) return;
        if (!s->have_swap || s->swap!=swap) s->motion_at=now;
        s->have_swap=true; s->swap=swap; s->sample_at=now;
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
    bool alternating=s->dir && s->dir!=dir && now>s->last_release && now-s->last_release<=1400000;
    s->dir=dir; s->last_release=now;
    if (!alternating) return;
    s->contact=id;
    if (s->active) {s->repeated=true; return;}
    if (s->notified && (now<=s->notified || now-s->notified<5000000)) return;
    s->active=true; s->event=now; s->notified=now; s->prior_sample=s->sample_at;
    s->repeated=false;
    emit(SWIPE_ARMED,s,now,arg);
}
static void swipe_tick(struct swipe_monitor *s,uint64_t now,swipe_emit emit,void *arg)
{
    if (!s->active || now<s->event || now-s->event<2500000) return;
    // The diagnostic notification and event ID remain anchored to the first
    // alternating pair. A final healthy swap may precede a later horizontal
    // gesture in the same burst. Require no progress after that newer gesture.
    if (now-s->event>6000000) {s->active=false; return;}
    if (s->sample_at<=s->prior_sample || s->sample_at<s->event ||
        (now>=s->sample_at && now-s->sample_at>2000000)) {
        emit(SWIPE_TELEMETRY_GAP,s,now,arg);
        s->active=false;
    } else if (s->repeated && s->have_swap && s->last_release>=s->motion_at &&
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
static void swipe_bytes(struct swipe_stream *s,const char *p,size_t n,swipe_emit emit,void *arg)
{
    for (size_t i=0;i<n;i++) {
        if (p[i]=='\n') {
            if (!s->skip) {s->line[s->used]=0;swipe_line(&s->watch,s->line,emit,arg);}
            s->used=0;s->skip=false;
        } else if (!s->skip) {
            if (s->used+1>=sizeof(s->line) || p[i]=='\0') {s->used=0;s->skip=true;}
            else s->line[s->used++]=p[i];
        }
    }
}
#endif
