#define WITHIN_PAIRED
#include "large.c"
#include <errno.h>
enum { pages=16384, threads=2 };
struct worker {
    ArmSmmu4KLiveArena arena;
    ArmSmmu4KLiveState state;
    ArmSmmu4KContextConfig context;
    ArmSmmu4KLiveVisibility visibility;
    ArmSmmu4KRange *batch;
    uint64_t *pool;
    pthread_mutex_t gate;
    unsigned published;
};
static pthread_mutex_t phase_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t change=PTHREAD_COND_INITIALIZER;
static int pending, allow;
static int publish_interleaved(void *ctx,volatile uint64_t *at,size_t sz) {
    struct worker *w=ctx;
    CHECK(sz==4096 && at>=w->pool && at<w->pool+POOL_PAGES*512 && !((uintptr_t)at%4096));
    if(++w->published==1) {
        pthread_mutex_lock(&phase_lock);pending++;pthread_cond_broadcast(&change);
        while(!allow)pthread_cond_wait(&change,&phase_lock);
        pthread_mutex_unlock(&phase_lock);
    }
    sched_yield();
    return 0;
}
static void *run(void *arg) {
    struct worker *w=arg;
    ArmSmmu4KLiveRegion lower={&w->arena,&w->state,NULL,0};
    ArmSmmu4KLiveResult r;
    pthread_mutex_lock(&w->gate);
    CHECK(!ArmSmmu4KLiveMapContextBatchExclusive(&io,0,&w->context,&lower,NULL,0,&w->visibility,w->batch,pages,4,&r));
    CHECK(r.complete && !r.must_retain_resources && r.descriptor_writes==pages && r.published_pages==pages/512+1);
    pthread_mutex_unlock(&w->gate);
    return NULL;
}
int main(void) {
    struct worker worker[threads]={0};pthread_t jobs[threads];
    for(int i=0;i<threads;i++) {
        struct worker *w=&worker[i];
        large_setup(pages);w->state=state;w->context=context;w->arena=arena;
        w->batch=ranges(pages,1);
        CHECK(!posix_memalign((void **)&w->pool,4096,sizeof tables));
        memcpy(w->pool,tables,sizeof tables);
        w->arena.mapping=w->pool;w->context.lower=&w->arena.config;w->context.lower_tables=&w->state.tables;
        w->visibility=(ArmSmmu4KLiveVisibility){w,publish_interleaved};
        for(size_t j=0;j<pages;j++)w->batch[j].physical+=UINT64_C(0x10000000)*i;
        CHECK(!pthread_mutex_init(&w->gate,NULL));
    }
    for(int i=0;i<threads;i++) CHECK(!pthread_create(jobs+i,NULL,run,&worker[i]));
    pthread_mutex_lock(&phase_lock);
    while(pending!=threads)pthread_cond_wait(&change,&phase_lock);
    /* Both contexts are midway through an update. The device gate still
     * excludes a fence-side reader at this exact instant for each one. */
    for(int i=0;i<threads;i++)CHECK(pthread_mutex_trylock(&worker[i].gate)==EBUSY);
    allow=1;pthread_cond_broadcast(&change);pthread_mutex_unlock(&phase_lock);
    for(int i=0;i<threads;i++){
        CHECK(!pthread_join(jobs[i],NULL));
        struct worker *w=&worker[i];pthread_mutex_lock(&w->gate);
        for(size_t j=0;j<pages;j++)
            CHECK(pte_from(&w->arena,&w->state,w->pool,w->batch[j].iova)==(w->batch[j].physical|source_permission_pte(3,0)|3));
        ArmSmmu4KLiveResult audit;CHECK(!ArmSmmu4KLiveAudit(&w->arena,&w->state,w->batch,pages,&audit));
        CHECK(w->published==pages/512+1);
        pthread_mutex_unlock(&w->gate);pthread_mutex_destroy(&w->gate);free(w->pool);free(w->batch);
    }
    puts("PASS simultaneous 64MiB transactions, independent contexts with same VA/different PA, gates still held during publications and all 32768 final leaves verified");
    return 0;
}
