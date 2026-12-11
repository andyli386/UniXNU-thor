#ifndef THOR_LOCAL_HEALTH_H
#define THOR_LOCAL_HEALTH_H
#include <dispatch/dispatch.h>
#include <stdatomic.h>
/* This worker and its outstanding callback live for the process lifetime. At
 * most one callback can be outstanding. No UI callback ever writes a file. */
struct local_health {
    atomic_bool ack;
    uint64_t ping, next_ping, next_periodic;
    bool pending, reported;
};
static void local_ack(void *context) {
    struct local_health *h=context;
    atomic_store_explicit(&h->ack,true,memory_order_release);
}
enum { capture_main_delayed=4, capture_periodic=5 };
static void local_health_tick(struct local_health *h,uint64_t now,struct swipe_channel *c) {
    if (!now) return;
    if (!h->next_periodic) h->next_periodic=now+8000000;
    if (h->pending && atomic_load_explicit(&h->ack,memory_order_acquire)) {
        h->pending=false;
        h->next_ping=now+1000000;
    }
    if (!h->pending && now>=h->next_ping) {
        h->pending=true;
        h->reported=false;
        h->ping=now;
        atomic_store_explicit(&h->ack,false,memory_order_relaxed);
        dispatch_async_f(dispatch_get_main_queue(),h,local_ack);
    }
    if (h->pending && !h->reported && now>=h->ping && now-h->ping>=2500000) {
        h->reported=true;
        swipe_save(c,"main-queue-delayed",h->ping,capture_main_delayed,now);
    }
    if (now>=h->next_periodic) {
        h->next_periodic=now+30000000;
        swipe_save(c,"periodic",now,capture_periodic,now);
    }
}
#endif
