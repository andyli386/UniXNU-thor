#include <assert.h>
#include <inttypes.h>
#include <mach/mach.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static _Thread_local unsigned calls;
static _Thread_local uintptr_t fail_once, fault;
static bool thor_stack_read(vm_address_t address, void *dst, vm_size_t bytes) {
    ++calls;
    if (address == fault) return false;
    if (fail_once == address && bytes > 16) {fail_once = 0;return false;}
    vm_size_t got = 0;
    return vm_read_overwrite(mach_task_self(),address,bytes,(vm_address_t)dst,&got)==KERN_SUCCESS && got==bytes;
}
#include "pair-under-test.h"
static const unsigned depth=20;
static unsigned walk(uintptr_t start, uintptr_t sp, uint64_t *chain,bool cached) {
    struct thor_unwind_window w = {0};
    uintptr_t fp=start;
    unsigned n=0;
    while(n<depth && fp && !(fp&15) && fp>=sp && fp-sp<8u*1024*1024) {
        uint64_t p[2];
        if (!(cached ? thor_unwind_pair(&w,fp,p) : thor_stack_read(fp,p,16))) break;
        chain[n++]=p[1];if (p[0]<=fp) break;fp=p[0];
    }
    return n;
}
static void pair(uintptr_t start, uintptr_t sp) {
    uint64_t a[20]={0},b[20]={0};unsigned na=walk(start,sp,a,false),nb=walk(start,sp,b,true);
    assert(na==nb&&!memcmp(a,b,sizeof(a)));
}
static int cmp(const void*a,const void*b){uint64_t x=*(const uint64_t*)a, y=*(const uint64_t*)b;return (x>y)-(x<y);}
static uint64_t timer(void){return clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);}
static void *parallel(void *p) {for(unsigned i=0;i<1000;i++) pair((uintptr_t)p,(uintptr_t)p);return NULL;}
int main(void) {
    const unsigned n=48,samples=121;
    char *mem;assert(!posix_memalign((void **)&mem,16384,n*32768));memset(mem,0,n*32768);
    for (unsigned t=0;t<n;t++) {
      uintptr_t fp=(uintptr_t)(mem+t*32768+4032); for(unsigned j=0;j<(t%16)+3;j++){
        uint64_t* p=(uint64_t*)fp;unsigned step=16+16*((t*7+j*3)%16);
        p[1]=UINT64_C(0x123456789)+t+j;
        p[0]=(j+1==(t%16)+3)?0:fp+step;
        fp+=step;
      }
      pair((uintptr_t)(mem+t*32768+4032),(uintptr_t)(mem+t*32768+4032));
    }
    uintptr_t start=(uintptr_t)(mem+4032);
    fail_once=start;pair(start,start);
    pair(start+1,start);pair(start,start+16);pair(start+(8u<<20),start);
    uint64_t *p=(uint64_t*)start;uint64_t saved=p[0];p[0]=start;pair(start,start);p[0]=start-16;pair(start,start);p[0]=start+17;pair(start,start);p[0]=saved;
    uint64_t a[20],b[20]; assert(walk(start,start,a,false)==walk(start,start,b,true));
    vm_address_t guard=0;assert(vm_allocate(mach_task_self(),&guard,vm_page_size*2,VM_FLAGS_ANYWHERE)==KERN_SUCCESS);
    assert(vm_protect(mach_task_self(),guard+vm_page_size,vm_page_size,0,VM_PROT_NONE)==KERN_SUCCESS);
    uint64_t *last=(uint64_t*)(guard+vm_page_size-16);
    last[0]=guard+vm_page_size;last[1]=777;pair((uintptr_t)last,(uintptr_t)last);
    assert(walk((uintptr_t)last,(uintptr_t)last,b,true)==1 && b[0]==777);
    assert(vm_deallocate(mach_task_self(),guard,2*vm_page_size)==KERN_SUCCESS);
    pthread_t threads[4];for(int i=0;i<4;i++)assert(!pthread_create(threads+i,0,parallel,mem+i*32768+4032));
    for(int i=0;i<4;i++)pthread_join(threads[i],NULL);
    uint64_t elapsed[2][121];unsigned sumcalls[2]={0},sumdepth[2]={0};
    uint64_t output[20];
    for (unsigned i=0;i<samples;i++)for(unsigned mode=0;mode<2;mode++) {
        unsigned cached=(mode+i)%2;calls=0;uint64_t before=timer();unsigned sum=0;
        for (unsigned t=0;t<n;t++) {uintptr_t first=(uintptr_t)(mem+t*32768+4032);sum+=walk(first,first,output,cached);}
        elapsed[cached][i]=timer()-before; sumcalls[cached]=calls;sumdepth[cached]=sum;
    }
    assert(sumdepth[0]==sumdepth[1]);
    for(int i=0;i<2;i++){qsort(elapsed[i],samples,sizeof(uint64_t),cmp);printf("%s records=%u reads=%u p50=%.1fus p95=%.1fus\n",i?"window":"base",sumdepth[i],sumcalls[i],elapsed[i][60]/1000.,elapsed[i][114]/1000.);}
    puts("Exact static traces, misalignment, guard page, fallback, pointer loops, bounds, 4000 concurrent walks passed");free(mem);
}
