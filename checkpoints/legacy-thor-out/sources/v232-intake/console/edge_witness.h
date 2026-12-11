#ifndef THOR_EDGE_WITNESS_H
#define THOR_EDGE_WITNESS_H
#include <dispatch/dispatch.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint edge_main_port;
static void edge_register_main(void) {
    if (!atomic_load_explicit(&edge_main_port,memory_order_relaxed) && pthread_main_np()) {
        /* Only the process main thread acquires this lifetime send right. */
        atomic_store_explicit(&edge_main_port,mach_thread_self(),memory_order_release);
    }
}
static void edge_precache(void *unused) {
    (void)unused;
    edge_register_main();
}
struct edge_pc { uint64_t pc,lr; int kr; };
static struct edge_pc edge_read_main(void) {
    struct edge_pc sample={.kr=KERN_INVALID_NAME};
    mach_port_t main=atomic_load_explicit(&edge_main_port,memory_order_acquire);
    if (!main) return sample;
    arm_thread_state64_t st={0};
    mach_msg_type_number_t n=ARM_THREAD_STATE64_COUNT;
    sample.kr=thread_get_state(main,ARM_THREAD_STATE64,(thread_state_t)&st,&n);
    if (sample.kr==KERN_SUCCESS) {
        sample.pc=arm_thread_state64_get_pc(st);
        sample.lr=arm_thread_state64_get_lr(st);
    }
    return sample;
}

struct edge_probe {
    uint64_t window, next, ping, first, for_word, retry;
    bool pending,finished;
    unsigned write_attempts;
    struct edge_pc first_pc;
    atomic_bool acknowledged;
};
static void edge_ack(void *ctx) {
    struct edge_probe *s=ctx;
    edge_register_main();
    atomic_store_explicit(&s->acknowledged,true,memory_order_release);
}
static void edge_accept(struct edge_probe *s,uint64_t word,uint64_t now) {
    uint64_t up=word>>focus_pid_bits;
    if (!(word&focus_pid_mask) || !up || word<=s->window || now<up || now-up>1000000) return;
    s->window=word; s->next=now;
}
/* One outstanding callback, including after a timeout. Old acks cannot clear a new probe.
 * The window rechecks through one second so an early successful callback does not mask a later stall. */
static void edge_tick(struct edge_probe *s,uint64_t now,int journal) {
    if (s->pending && atomic_load_explicit(&s->acknowledged,memory_order_acquire))
        s->pending=false;
    if (!s->pending && s->window && now>=s->next && now>=(s->window>>focus_pid_bits) &&
        now-(s->window>>focus_pid_bits)<=1000000 && (!s->finished || s->for_word!=s->window)) {
        s->pending=true; s->finished=false; s->first=0; s->retry=0; s->write_attempts=0; s->for_word=s->window;
        s->next=now+150000;
        atomic_store_explicit(&s->acknowledged,false,memory_order_relaxed);
        dispatch_async_f(dispatch_get_main_queue(),s,edge_ack);
        s->ping=capture_event_us();
        return;
    }
    if (!s->pending || s->finished || now<s->ping || now-s->ping<100000) return;
    if (!s->first) {
        struct edge_pc first=edge_read_main();
        if (atomic_load_explicit(&s->acknowledged,memory_order_acquire)) return;
        s->first_pc=first; s->first=capture_event_us();
        return;
    }
    if (now<s->first || now-s->first<100000 || now<s->retry) return;
    struct edge_pc second=edge_read_main();
    uint64_t sample=capture_event_us();
    if (atomic_load_explicit(&s->acknowledged,memory_order_acquire)) return;
    char line[thor_line_max+1];
    int n=snprintf(line,sizeof(line),"thor-edge-main stage=queue-delayed up_us=%llu app_pid=%u ping_us=%llu first_us=%llu sample_us=%llu kr=%d/%d pc=%llx/%llx lr=%llx/%llx\n",
        (unsigned long long)(s->for_word>>focus_pid_bits),(unsigned)(s->for_word&focus_pid_mask),
        (unsigned long long)s->ping,(unsigned long long)s->first,(unsigned long long)sample,
        s->first_pc.kr,second.kr,(unsigned long long)s->first_pc.pc,(unsigned long long)second.pc,
        (unsigned long long)s->first_pc.lr,(unsigned long long)second.lr);
    ++s->write_attempts;
    bool stored=n>0 && (size_t)n<sizeof(line) && thor_stall_write(journal,line,(size_t)n);
    /* Retry a failed durable write once, then go back to sleep. */
    s->finished=stored || s->write_attempts>=2;
    if (!s->finished) s->retry=sample+250000;
}
/* Wake for the next measurement, not once per display frame. A reported
 * unacknowledged probe stays resident until a later gesture or notification. */
static int edge_timeout(const struct edge_probe *s,uint64_t now) {
    uint64_t deadline;
    if (s->pending && !s->finished) {
        deadline=(s->first?s->first:s->ping)+100000;
        if (deadline<s->retry) deadline=s->retry;
    } else {
        uint64_t up=s->window>>focus_pid_bits;
        if (!up || now<up || now-up>1000000 || (s->finished && s->for_word==s->window))
            return -1;
        deadline=s->pending?now+100000:s->next;
        if (deadline>up+1000000) return -1;
    }
    if (deadline<=now) return 0;
    return (int)((deadline-now+999)/1000);
}
struct edge_worker { int journal; char key[100]; };
static void *edge_consume(void *ctx) {
    struct edge_worker *w=ctx;
    static struct edge_probe probe;
    for (;;) {
        int token=-1,fd=-1;
        if (notify_register_file_descriptor(w->key,&fd,0,&token)!=NOTIFY_STATUS_OK) { sleep(1); continue; }
        for (;;) {
            uint64_t now=capture_event_us(),word=0;
            if (notify_get_state(token,&word)==NOTIFY_STATUS_OK) edge_accept(&probe,word,now);
            edge_tick(&probe,now,w->journal);
            int timeout=edge_timeout(&probe,capture_event_us());
            struct pollfd watched={.fd=fd,.events=POLLIN};
            int rc=poll(&watched,1,timeout);
            if (!rc || (rc<0 && errno==EINTR)) continue;
            uint32_t wake;
            if (rc>0 && (watched.revents&POLLIN) && read(fd,&wake,sizeof(wake))==sizeof(wake)) continue;
            notify_cancel(token);
            break;
        }
    }
    return NULL;
}
static void edge_key(char key[100],const char *boot) {
    snprintf(key,100,"com.pong.thor.edge-main.%s",boot);
}
static bool edge_start(int journal,const char *boot) {
    static struct edge_worker w;
    if (journal<0) return false;
    w.journal=journal;
    edge_key(w.key,boot);
    pthread_t thread;
    if (pthread_create(&thread,NULL,edge_consume,&w)) return false;
    pthread_detach(thread);
    dispatch_async_f(dispatch_get_main_queue(),NULL,edge_precache);
    return true;
}
#endif
