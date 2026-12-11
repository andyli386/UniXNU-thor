#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static uint64_t read_ns(clockid_t which) {
    struct timespec value;
    if (clock_gettime(which, &value)) exit(2);
    return (uint64_t)value.tv_sec*1000000000u + value.tv_nsec;
}
static int ascending(const void *a, const void *b) {
    uint64_t left=*(const uint64_t *)a, right=*(const uint64_t *)b;
    return (left>right)-(left<right);
}
int main(void) {
    enum { Samples=5000 };
    uint64_t costs[Samples],previous=read_ns(CLOCK_THREAD_CPUTIME_ID);
    for (unsigned i=0;i<Samples;++i) {
        uint64_t before=read_ns(CLOCK_MONOTONIC);
        uint64_t cpu=read_ns(CLOCK_THREAD_CPUTIME_ID);
        uint64_t after=read_ns(CLOCK_MONOTONIC);
        if (cpu<previous || after<before) return 3;
        previous=cpu;
        costs[i]=after-before;
    }
    qsort(costs,Samples,sizeof(*costs),ascending);
    uint64_t start=read_ns(CLOCK_THREAD_CPUTIME_ID);
    uint64_t wall=read_ns(CLOCK_MONOTONIC);
    usleep(100000);
    uint64_t end=read_ns(CLOCK_THREAD_CPUTIME_ID);
    uint64_t elapsed=read_ns(CLOCK_MONOTONIC)-wall;
    printf("macOS ARM64, %d calls p50=%" PRIu64 "ns p99=%" PRIu64 "ns; sleep=%" PRIu64 "us main_thread_cpu=%" PRIu64 "us\n",
           Samples,costs[Samples/2],costs[Samples*99/100],elapsed/1000,(end-start)/1000);
    return end<start || elapsed<90000000 || end-start>=elapsed/4;
}
