#ifndef THOR_RETURN_RUNTIME_H
#define THOR_RETURN_RUNTIME_H
#include "return_tail.h"
#include "role_receipt227.h"
#include "edge_main.h"
struct return_record {
    struct return_tail sample;
    const char *stage;
    uint64_t at;
};
struct return_packet {
    struct return_tail state;
    struct edge_source edge;
    int edge_token;
    struct return_record records[8];
    unsigned count, omitted;
    uint64_t now, announced;
    struct swipe_channel *channel;
};
static void return_collect(const char *stage,const struct return_tail *s,uint64_t at,void *arg) {
    struct return_packet *p=arg;
    unsigned i=p->count;
    if (i && p->records[i-1].sample.background==s->background) --i;
    else if (i<sizeof(p->records)/sizeof(p->records[0])) ++p->count;
    else { --i; ++p->omitted; }
    p->records[i]=(struct return_record){*s,stage,at};
}
static void return_received(const char *line,void *arg) {
    struct return_packet *p=arg;
    role227_capture(line,p->now);
    uint64_t word=edge_line(&p->edge,line,p->now);
    if (word) {
        char key[100];
        edge_key(key,p->channel->boot);
        if (p->edge_token<0) {
            int token;
            if (notify_register_check(key,&token)==NOTIFY_STATUS_OK) p->edge_token=token;
        }
        if (p->edge_token>=0 && notify_set_state(p->edge_token,word)==NOTIFY_STATUS_OK)
            (void)notify_post(key);
    }
    return_line(&p->state,line,p->now,return_collect,p);
}
static void return_flush(struct return_packet *p) {
    struct swipe_channel *c=p->channel;
    for (unsigned i=0;i<p->count;i++) {
        const struct return_record *r=&p->records[i];
        const struct return_tail *s=&r->sample;
        if (s->down && p->announced!=s->down && return_subscribe(c) &&
            notify_set_state(c->return_token,s->down)==NOTIFY_STATUS_OK) {
            p->announced=s->down;
            (void)notify_post(c->key);
        }
        char line[thor_line_max+1];
        int n=snprintf(line,sizeof(line),
            "thor-return-v214 stage=%s event_us=%llu bg_us=%llu src=%u/%s down_us=%llu up_us=%llu contact=%llu "
            "finger=%llu move=%u/%u done_us=%llu swap=%llu fg_us=%llu role_seen=%u/%s evicted=%u skipped=%u\n",
            r->stage,(unsigned long long)r->at,(unsigned long long)s->background,s->app_pid,s->app_name,
            (unsigned long long)s->down,(unsigned long long)s->up,(unsigned long long)s->contact,
            (unsigned long long)s->finger,s->dx,s->dy,(unsigned long long)s->frame_at,
            (unsigned long long)s->swap,(unsigned long long)s->next_at,s->next_pid,
            s->next_name[0]?s->next_name:"-",s->evicted_frames,p->omitted);
        if (n>0 && (size_t)n<sizeof(line) && !swipe_image_line(c,line)) {
            /* Retain the current evidence through a transient write failure. */
            p->count-=i;
            memmove(p->records,p->records+i,p->count*sizeof(p->records[0]));
            return;
        }
    }
    p->count=p->omitted=0;
}
#endif
