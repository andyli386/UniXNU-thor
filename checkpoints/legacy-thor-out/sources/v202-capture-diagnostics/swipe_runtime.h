#ifndef THOR_SWIPE_RUNTIME_H
#define THOR_SWIPE_RUNTIME_H
#include <dlfcn.h>
#include <notify.h>
#include "stall_store.h"
#include "capture_clock.h"
#include "swipe_watch.h"
#include "swipe_stack.h"

struct swipe_channel {
    int token, fd;
    char boot[64], key[100];
    const char *role;
    uint64_t last_rejected;
};

static bool swipe_record(struct swipe_channel *c,const char *stage,uint64_t event,unsigned reason,
                         uint64_t contact,uint64_t swap,uint64_t sample)
{
    char line[368];
    int n=snprintf(line,sizeof(line),
        "thor-swipe-v202 role=%s boot=%s pid=%d stage=%s event_us=%llu reason=%u contact=%llu swap=%llu sample_us=%llu\n",
        c->role,c->boot,getpid(),stage,(unsigned long long)event,reason,
        (unsigned long long)contact,(unsigned long long)swap,(unsigned long long)sample);
    if (n<=0 || (size_t)n>=sizeof(line)) return false;
    if (c->fd<0) c->fd=thor_stall_open(c->role,c->boot);
    return c->fd>=0 && thor_stall_write(c->fd,line,(size_t)n);
}
static bool swipe_image_line(void *context,const char *line) {
    struct swipe_channel *c=context;
    if(c->fd<0) c->fd=thor_stall_open(c->role,c->boot);
    return c->fd>=0 && thor_stall_write(c->fd,line,strlen(line));
}
static void swipe_start_record(struct swipe_channel *c) {
    char line[256];
    int n=snprintf(line,sizeof(line),"thor-swipe-v202 role=%s stage=startup raw_us=%llu monotonic_ms=%llu\n",
        c->role,(unsigned long long)capture_event_us(),(unsigned long long)monotonic_ms());
    if(n>0 && (size_t)n<sizeof(line)) (void)swipe_image_line(c,line);
}
static bool swipe_channel_init(struct swipe_channel *c,const char *role)
{
    *c=(struct swipe_channel){.token=-1,.fd=-1,.role=role};
    size_t n=sizeof(c->boot);
    if (sysctlbyname("kern.bootsessionuuid",c->boot,&n,NULL,0)!=0 || n==0 || n>sizeof(c->boot)) return false;
    c->boot[sizeof(c->boot)-1]=0;
    if (strlen(c->boot)!=36) return false;
    snprintf(c->key,sizeof(c->key),"com.pong.thor.swipe-v202.%s",c->boot);
    return true;
}
static bool swipe_subscribe(struct swipe_channel *c)
{
    if (c->token>=0) return true;
    int token;
    if (notify_register_check(c->key,&token)!=NOTIFY_STATUS_OK) return false;
    c->token=token;
    return true;
}
static void swipe_save(struct swipe_channel *c,const char *stage,uint64_t event,unsigned reason,uint64_t sample) {
    swipe_record(c,stage,event,reason,0,0,sample);
    bool saved=thor_swipe_snapshot(c->role,c->boot,event,reason);
    swipe_record(c,saved?"stack-complete":"stack-failed",event,reason,0,0,sample);
}
#include "local_health.h"
static void swipe_publish(enum swipe_reason reason,const struct swipe_monitor *s,uint64_t observed,void *arg)
{
    struct swipe_channel *c=arg;
    uint64_t uptime=capture_event_us();
    if (!capture_fresh(uptime,s->event,10000000)) {
        if (!c->last_rejected || (uptime>=c->last_rejected && uptime-c->last_rejected>=10000000)) {
            c->last_rejected=uptime;
            swipe_record(c,"source-clock-rejected",s->event,reason,s->contact,s->swap,uptime);
        }
        return;
    }
    const char *stage=reason==SWIPE_ARMED?"armed":reason==SWIPE_NO_PROGRESS?"stalled":"telemetry-gap";
    bool sent=false;
    if (swipe_subscribe(c) && notify_set_state(c->token,s->event*4+reason)==NOTIFY_STATUS_OK)
        sent=notify_post(c->key)==NOTIFY_STATUS_OK;
    swipe_record(c,stage,s->event,reason,s->contact,s->swap,s->sample_at);
    if (!sent) swipe_record(c,"notify-failed",s->event,reason,s->contact,s->swap,observed);
}
static void *swipe_consume(void *role_ptr)
{
    const char *role=role_ptr;
    struct swipe_channel c;
    if (!swipe_channel_init(&c,role)) return NULL;
    swipe_start_record(&c);
    uint64_t last=0;
    static struct local_health health;
    struct thor_loaded_state images={0};
    bool board=!strcmp(role,"backboardd");
    bool started=false;
    for (;;) {
        if (!started) {
            void (*start_snapshot)(const char *)=dlsym(RTLD_DEFAULT,"pong_boot_snapshot_start");
            if (start_snapshot) {start_snapshot(role); started=true;}
        }
        uint64_t state=0;
        if (swipe_subscribe(&c) && notify_get_state(c.token,&state)==NOTIFY_STATUS_OK && state && state!=last) {
            last=state;
            uint64_t event=state/4, now=capture_event_us();
            unsigned reason=(unsigned)(state%4);
            // On relaunch, allow a fresh retained event even if its notify_post was missed.
            if (reason && capture_fresh(now,event,12000000))
                swipe_save(&c,"observed",event,reason,now);
        }
        if(board) thor_loaded_tick(&images,monotonic_ms(),swipe_image_line,&c);
        local_health_tick(&health,capture_event_us(),&c);
        usleep(250000);
    }
    return NULL;
}
#endif
