/* Captured by runningboardd's console reader, drained on a private I/O queue.
 * The existing 2s snapshot throttle does not discard role transitions here. */
#ifndef THOR_ROLE_RECEIPT_227_H
#define THOR_ROLE_RECEIPT_227_H
#include <dispatch/dispatch.h>
#include <inttypes.h>

enum { role227_ring = 32, role227_chunk = 4 };
struct role227_event { uint64_t sequence, at; unsigned pid, fg; char name[32]; };
struct role227_sink {
    pthread_mutex_t lock;
    dispatch_queue_t queue;
    struct role227_event events[role227_ring];
    uint64_t sequence, retired;
    int fd;
    bool active;
};
static struct role227_sink role227 = { .lock=PTHREAD_MUTEX_INITIALIZER, .fd=-1 };

static bool role227_parse(const char *line,uint64_t now,struct role227_event *event)
{
    const char tag[]="THOR APP ROLE V205: ";
    if (*line=='[') {
        const char *p=line+1;
        while (*p==' ') ++p;
        if (*p<'0'||*p>'9') return false;
        while (*p>='0'&&*p<='9') ++p;
        if (*p++!='.') return false;
        for (unsigned i=0;i<6;++i) { if (*p<'0'||*p>'9') return false; ++p; }
        if (strncmp(p,"]: ",3)) return false;
        line=p+3;
    }
    if (strncmp(line,tag,sizeof(tag)-1)) return false;
    uint64_t at,pid,fg;
    if (!swipe_field(line," at_us=",&at) || !at || at>now ||
        !swipe_field(line," pid=",&pid) || !pid || pid>INT32_MAX ||
        !swipe_field(line," foreground=",&fg) || fg>1) return false;
    const char *name=strstr(line," name=");
    if (!name) return false;
    name+=6;
    size_t n=strcspn(name,"\r\n");
    if (!n||n>=sizeof(event->name)) return false;
    for (size_t i=0;i<n;++i) {
        unsigned char c=(unsigned char)name[i];
        event->name[i]=c<=32||c>126||c=='/'||c==','?'_':(char)c;
    }
    event->name[n]=0;
    event->at=at;event->pid=(unsigned)pid;event->fg=(unsigned)fg;
    return true;
}

static void role227_drain(void *arg)
{
    struct role227_sink *s=arg;
    for (;;) {
        struct role227_event batch[role227_chunk];
        unsigned n=0; uint64_t first,missing;
        pthread_mutex_lock(&s->lock);
        if (s->sequence==s->retired) {s->active=false;pthread_mutex_unlock(&s->lock);return;}
        first=s->retired+1;
        if (s->sequence-first>=role227_ring) first=s->sequence-role227_ring+1;
        missing=first-s->retired-1;
        while (n<role227_chunk && first+n<=s->sequence) {
            batch[n]=s->events[(first-1+n)%role227_ring];++n;
        }
        int fd=s->fd;
        pthread_mutex_unlock(&s->lock);
        char text[thor_line_max+1];
        int k=snprintf(text,sizeof(text),"thor-role-v227 first=%" PRIu64 " lost=%" PRIu64 " events=",first,missing);
        bool ok=k>0 && (size_t)k<sizeof(text);
        for (unsigned i=0;ok && i<n;++i) {
            const struct role227_event *e=&batch[i];
            int a=snprintf(text+k,sizeof(text)-(size_t)k,"%s%" PRIu64 "/%u/%u/%s",i?",":"",e->at,e->pid,e->fg,e->name);
            ok=a>0 && (size_t)a<sizeof(text)-(size_t)k-1;
            if (ok) k+=a;
        }
        if (ok) {text[k++]='\n';ok=thor_stall_write(fd,text,(size_t)k);}
        pthread_mutex_lock(&s->lock);
        if (ok) s->retired=first+n-1;
        else s->active=false; /* existing backlog is retried at the next poll */
        pthread_mutex_unlock(&s->lock);
        if (!ok) return;
    }
}

static void role227_capture(const char *line,uint64_t now)
{
    struct role227_event e={0};
    if (!role227.queue || !role227_parse(line,now,&e)) return;
    pthread_mutex_lock(&role227.lock);
    if (role227.sequence<UINT64_MAX-role227_ring) {
        e.sequence=++role227.sequence;
        role227.events[(e.sequence-1)%role227_ring]=e;
    }
    pthread_mutex_unlock(&role227.lock);
}
static void role227_kick(int fd)
{
    if (!role227.queue || fd<0) return;
    pthread_mutex_lock(&role227.lock);
    bool kick=!role227.active && role227.retired!=role227.sequence;
    if(kick){role227.fd=fd;role227.active=true;}
    pthread_mutex_unlock(&role227.lock);
    if(kick)dispatch_async_f(role227.queue,&role227,role227_drain);
}
#endif
