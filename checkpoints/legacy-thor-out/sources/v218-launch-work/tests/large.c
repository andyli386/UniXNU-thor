/* ARM64 host fixture. Uses the kit's register simulator and independent PTE walk. */
#define main upstream_main
#include "large_fixture.inc"
#undef main
#include <pthread.h>
#include <time.h>
#include <sched.h>

static uint64_t ns(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;
}
static int cmpu(const void *a,const void *b) {
    uint64_t l=*(const uint64_t*)a,r=*(const uint64_t*)b;return (l>r)-(l<r);
}
static void large_setup(size_t pages) {
    /* Start 4 KiB before an L3 boundary to cover partial tables at each end. */
    setup(48,0,48,0,0x1ff000);
    state=(ArmSmmu4KLiveState){0};arena.bytes=pages*4096;arena.config.leaf_budget=pages;
    CHECK(ArmSmmu4KLivePrepare(&arena,&state)==ArmSmmu4KSuccess);
    ArmSmmu4KRange one=resource(1,3,0);
    reset_counters(); CHECK(!update(NULL,0,&one,1) && result.whole_verification);
    reset_counters(); CHECK(!update(&one,1,&one,0));
}
static ArmSmmu4KStatus transact(const ArmSmmu4KRange *batch,size_t count,int map) {
    ArmSmmu4KLiveRegion lower={&arena,&state,map?NULL:batch,map?0:count};
    if(map)return ArmSmmu4KLiveMapContextBatchExclusive(&io,0,&context,&lower,NULL,0,&visibility,batch,count,4,&result);
    return ArmSmmu4KLiveUpdateContextBatch(&io,0,&context,&lower,NULL,0,&visibility,batch,count,0,4,&result);
}
static ArmSmmu4KRange *ranges(size_t pages,int scatter) {
    ArmSmmu4KRange *batch=calloc(scatter?pages:1,sizeof *batch);CHECK(batch);
    if(!scatter){*batch=resource((unsigned)pages,3,0);return batch;}
    for(size_t i=0;i<pages;i++) {
        batch[i]=resource(1,3,0);batch[i].iova+=i*4096;
        /* Reverse order and leave one source page gap between logical neighbors. */
        batch[i].physical+=(pages-1-i)*8192;
    }
    return batch;
}
static void bench(unsigned mib,int scatter) {
    size_t pages=mib*256,count=scatter?pages:1;
    large_setup(pages);
    ArmSmmu4KRange *batch=ranges(pages,scatter);
    enum { rounds=97, warmup=7 };
    uint64_t times[2][rounds],reads[2]={0},writes=0,published=0;
    for(int pass=-warmup;pass<rounds;pass++) {
        for(int k=0;k<2;k++) {
            reset_counters();
            const uint64_t start=ns();CHECK(transact(batch,count,!k)==ArmSmmu4KSuccess);
            const uint64_t elapsed=ns()-start;
            if(pass>=0)times[k][pass]=elapsed;
            CHECK(result.descriptor_writes==pages && result.published_pages==pages/512+1);
            CHECK(!state.poisoned && result.complete && !result.must_retain_resources);
            reads[k]=result.descriptor_reads;writes=result.descriptor_writes;published=result.published_pages;
            if(pass==0){
                ArmSmmu4KLiveResult audit;
                CHECK(!ArmSmmu4KLiveAudit(&arena,&state,k?NULL:batch,k?0:count,&audit));
                for(size_t i=0;i<pages;i++) {
                    uint64_t pa=scatter?batch[i].physical:batch[0].physical+i*4096;
                    CHECK(pte(arena.iova+i*4096)==(k?0:pa|source_permission_pte(3,0)|3));
                }
            }
        }
    }
    for(int k=0;k<2;k++) {
        qsort(times[k],rounds,sizeof(uint64_t),cmpu);
        printf("mib=%u layout=%s op=%s inputs=%zu p50_us=%.2f p95_us=%.2f reads=%llu writes=%llu publish=%llu rounds=%d\n",
        mib,scatter?"scattered":"contiguous",k?"unmap":"map",count,
        times[k][rounds/2]/1000.,times[k][rounds*95/100]/1000.,
        (unsigned long long)reads[k],(unsigned long long)writes,(unsigned long long)published,rounds);
    }
    free(batch);
}
static volatile uint64_t *alter;
static int corrupt(void *cookie,volatile uint64_t *page,size_t bytes) {
    int rc=publish(cookie,page,bytes);
    if(f.publication_calls==1 && alter)*alter^=1;
    return rc;
}
static void faults(void) {
    for(int test=0;test<3;test++){
        large_setup(16384); ArmSmmu4KRange *batch=ranges(16384,1);
        volatile uint64_t *root=&tables[0],*table=tables;
        uint64_t va=batch[768].iova;
        for(unsigned level=0;level<3;level++) {
            uint64_t entry=table[(va>>(39-level*9))&511];
            CHECK((entry&3)==3);table=tables+((entry&UINT64_C(0xfffffffff000))-arena.config.table_physical)/8;
        }
        volatile uint64_t *leaf=table+((va>>12)&511);
        reset_counters(); visibility.publish_table_page=corrupt;
        if(test==0)*leaf=1;
        alter=test==1?root:test==2?leaf:NULL;
        CHECK(transact(batch,16384,1)==ArmSmmu4KStateMismatch);
        CHECK(!result.complete && result.must_retain_resources && state.poisoned);
        if(test==0)CHECK(!result.descriptor_writes && !result.published_pages);
        else CHECK(result.descriptor_writes==16384);
        CHECK(transact(batch,16384,1)!=ArmSmmu4KSuccess);
        free(batch);
    }
    puts("PASS 64MiB incremental graph fault before map, during publication (parent and later leaf), poison and retry refusal");
}
#ifndef WITHIN_PAIRED
int main(void) {
    for(unsigned mb=32;mb<=64;mb*=2) for(int scatter=0;scatter<2;scatter++)bench(mb,scatter);
    faults();
    return 0;
}

#endif
