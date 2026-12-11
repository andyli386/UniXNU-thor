#define WITHIN_PAIRED
#include "large.c"
static ArmSmmu4KStatus remove_ranges(const ArmSmmu4KRange *before, size_t count,
                                      const ArmSmmu4KRange *changes, size_t n) {
    ArmSmmu4KLiveRegion lower={&arena,&state,before,count};
    reset_counters();
    return ArmSmmu4KLiveUpdateContextBatch(&io,0,&context,&lower,NULL,0,&visibility,changes,n,0,4,&result);
}
static volatile uint64_t *leaf_at(uint64_t va) {
    volatile uint64_t *t=tables;
    for(unsigned level=0;level<3;++level) {
        uint64_t entry=t[(va>>(39-9*level))&511];
        CHECK((entry&3)==3); t=tables+((entry&UINT64_C(0xfffffffff000))-arena.config.table_physical)/8;
    }
    return t+((va>>12)&511);
}
int main(void) {
    for(int layout=0;layout<2;layout++) {
        size_t n=layout?1024:1;
        for(int mode=0;mode<8;mode++) {
            large_setup(1024);
            ArmSmmu4KRange *a=ranges(1024,layout);
            ArmSmmu4KRange *b=calloc(n,sizeof(*a)); CHECK(b);memcpy(b,a,n*sizeof(*a));
            reset_counters();CHECK(!transact(a,n,1));
            size_t i=n-1;
            if(mode==0) { CHECK(!remove_ranges(a,n,a,n)); CHECK(result.descriptor_writes==1024); }
            if(mode==1) { CHECK(!remove_ranges(a,n,b,n)); CHECK(result.descriptor_writes==1024); }
            if(mode==2 || mode==3) {
                ArmSmmu4KRange *wrong=mode==2?a:b;
                wrong[i].physical+=4096;
                CHECK(remove_ranges(a,n,wrong,n)==ArmSmmu4KStateMismatch);
                CHECK(!result.descriptor_writes && !result.published_pages);
                CHECK(state.poisoned==(mode==2));
            }
            if(mode==4) {
                *leaf_at(a[i].iova)^=(1u<<7);
                CHECK(remove_ranges(a,n,a,n)==ArmSmmu4KStateMismatch && state.poisoned);
                CHECK(!result.descriptor_writes && !result.published_pages);
            }
            if(mode==5) {
                a[i].permissions=0;
                CHECK(remove_ranges(a,n,a,n)!=ArmSmmu4KSuccess);
                CHECK(!result.descriptor_writes && !result.published_pages);
            }
            if(mode==6 && layout) {
                a[i].iova=a[i-1].iova;
                CHECK(remove_ranges(a,n,a,n)==ArmSmmu4KOverlap);
                CHECK(!result.descriptor_writes);
            }
            if(mode==7 && layout) {
                CHECK(remove_ranges(a,n-1,a,n)==ArmSmmu4KStateMismatch);
                CHECK(!result.descriptor_writes && !state.poisoned);
            }
            free(a);free(b);
        }
    }
    puts("PASS same and separate range arrays, unequal counts, contiguous/scattered, nonaligned table boundary, invalid IOVA/permission, corrupt software or actual PTE, poisoning, all hardware descriptor stores/verifications");
    return 0;
}
