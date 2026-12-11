#define WITHIN_PAIRED
#include "large.c"
#undef main
extern __typeof__(ArmSmmu4KLiveMapContextBatchExclusive) CandidateArmSmmu4KLiveMapContextBatchExclusive;
extern __typeof__(ArmSmmu4KLiveUpdateContextBatch) CandidateArmSmmu4KLiveUpdateContextBatch;
static ArmSmmu4KStatus timed_tx(const ArmSmmu4KRange *batch,size_t count,int map,int candidate) {
    ArmSmmu4KLiveRegion lower={&arena,&state,map?NULL:batch,map?0:count};
    __typeof__(&ArmSmmu4KLiveMapContextBatchExclusive) map_func=candidate?CandidateArmSmmu4KLiveMapContextBatchExclusive:ArmSmmu4KLiveMapContextBatchExclusive;
    __typeof__(&ArmSmmu4KLiveUpdateContextBatch) modify=candidate?CandidateArmSmmu4KLiveUpdateContextBatch:ArmSmmu4KLiveUpdateContextBatch;
    if(map)return map_func(&io,0,&context,&lower,NULL,0,&visibility,batch,count,4,&result);
    return modify(&io,0,&context,&lower,NULL,0,&visibility,batch,count,0,4,&result);
}
static void compare(unsigned mb,int scatter) {
    const size_t pages=mb*256,count=scatter?pages:1;
    large_setup(pages);
    ArmSmmu4KRange *batch=ranges(pages,scatter);
    enum { rounds=151 };
    uint64_t elapsed[2][2][rounds];
    for(int n=-20;n<rounds;n++)for(int which=0;which<2;which++) {
        int impl=(n&1)^which;
        for(int op=0;op<2;op++){
            reset_counters();uint64_t a=ns();
            CHECK(!timed_tx(batch,count,!op,impl));
            uint64_t dur=ns()-a;
            if(n>=0)elapsed[impl][op][n]=dur;
            CHECK(result.complete && result.descriptor_writes==pages && result.published_pages==pages/512+1);
            const size_t reads=2*pages+12*(pages/512+1);
            CHECK(result.descriptor_reads==reads);
        }
    }
    for(int op=0;op<2;op++){
        for(int i=0;i<2;i++)qsort(elapsed[i][op],rounds,sizeof(uint64_t),cmpu);
        printf("%uMiB %s %s base_p50/p95=%.1f/%.1f us candidate_p50/p95=%.1f/%.1f us reads %zu -> %zu; writes %zu, published %zu; %d paired samples\n",
            mb,scatter?"scattered":"contiguous",op?"unmap":"map",elapsed[0][op][rounds/2]/1000.,elapsed[0][op][rounds*95/100]/1000.,
            elapsed[1][op][rounds/2]/1000.,elapsed[1][op][rounds*95/100]/1000.,2*pages+12*(pages/512+1),2*pages+12*(pages/512+1),pages,pages/512+1,rounds);
    }
    free(batch);
}
int main(void) {
    for(int scatter=0;scatter<2;scatter++){ compare(18,scatter); compare(32,scatter); compare(64,scatter); }
    return 0;
}
