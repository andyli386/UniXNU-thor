#define WITHIN_PAIRED
#include "large.c"
int main(void) {
    faults();
    for(unsigned offset=0;offset<4;++offset) {
        large_setup(1540);
        ArmSmmu4KRange *all=ranges(1540,1);
        size_t positions[]={0,1,513,1537};
        ArmSmmu4KRange one=all[positions[offset]];
        reset_counters();CHECK(!transact(&one,1,1));
        ArmSmmu4KLiveRegion old={&arena,&state,&one,1};
        ArmSmmu4KRange add=one;
        reset_counters();
        CHECK(ArmSmmu4KLiveMapContextBatchExclusive(&io,0,&context,&old,NULL,0,
              &visibility,&add,1,4,&result)==ArmSmmu4KStateMismatch);
        CHECK(!state.poisoned && !result.descriptor_writes && !result.published_pages);
        reset_counters();add=all[positions[(offset+1)%4]];
        CHECK(!ArmSmmu4KLiveMapContextBatchExclusive(&io,0,&context,&old,NULL,0,
              &visibility,&add,1,4,&result));
        CHECK(result.descriptor_writes==1 && result.published_pages==1);
        free(all);
    }
    puts("PASS sorted nonempty before ranges: overlap rejected before stores, separated change accepted");
    return 0;
}
