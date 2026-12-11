#include <mach/mach.h>
#include <mach-o/dyld_images.h>
#include <mach-o/loader.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include <time.h>
#include <pthread.h>

enum { N = 1024, R = 51 };
static struct dyld_all_image_infos infos;
static struct dyld_image_info images[N];
static struct fixture { struct mach_header_64 h; struct uuid_command u; struct segment_command_64 t; } bins[2];
static char paths[N][256] __attribute__((aligned(4096)));
static atomic_ulong reads;
static atomic_uint header_calls;
static const void *fail_once;
static unsigned change_at;
static kern_return_t fixture_info(task_name_t task,task_flavor_t flavor,task_info_t out,mach_msg_type_number_t *count)
{
    (void)task; (void)flavor; assert(*count>=TASK_DYLD_INFO_COUNT);
    task_dyld_info_data_t di = {0};
    di.all_image_info_addr=(uintptr_t)&infos; di.all_image_info_size=sizeof(infos);
    memcpy(out,&di,sizeof(di)); return KERN_SUCCESS;
}
static kern_return_t fixture_read(vm_map_t task,vm_address_t address,vm_size_t size,vm_address_t dest,vm_size_t *n)
{
    atomic_fetch_add_explicit(&reads,1,memory_order_relaxed);
    if (fail_once && address==(uintptr_t)fail_once) {fail_once=NULL;return KERN_INVALID_ADDRESS;}
    if (address==(uintptr_t)&infos && atomic_fetch_add(&header_calls,1)+1==change_at) ++infos.infoArrayChangeTimestamp;
    return vm_read_overwrite(task,address,size,dest,n);
}
#define task_info fixture_info
#define vm_read_overwrite fixture_read
#include "loaded_image_identity.h"
#undef task_info
#undef vm_read_overwrite
struct capture { unsigned n;char lines[1536]; };
static bool emit(void *ctx,const char *line)
{
    struct capture *s=ctx;assert(strlen(s->lines)+strlen(line)<sizeof(s->lines));strcat(s->lines,line);++s->n;return true;
}
static bool deny(void *ctx,const char *line){(void)ctx;(void)line;return false;}
static struct capture grab(unsigned n)
{
    struct capture s={0}; assert(thor_loaded_snapshot(emit,&s)); assert(s.n==n);return s;
}
static void setup(void)
{
    infos.version=15;infos.infoArray=images;infos.infoArrayCount=N;infos.infoArrayChangeTimestamp=5;
    for(unsigned i=0;i<N;i++) {
        snprintf(paths[i],sizeof(paths[i]),"/Library/Frameworks/lib%04u.dylib",i);
        images[i].imageFilePath=paths[i];
    }
    const char *names[2]={"PongMetalBridge.dylib","libvulkan_freedreno.dylib"};
    for(unsigned i=0;i<2;i++) {
        unsigned slot=i?799:27;
        snprintf(paths[slot],sizeof(paths[slot]),"/tmp/%s",names[i]);
        images[slot].imageLoadAddress=(struct mach_header*)&bins[i];
        bins[i].h=(struct mach_header_64){.magic=MH_MAGIC_64,.filetype=MH_DYLIB,.ncmds=2,.sizeofcmds=sizeof(bins[i].u)+sizeof(bins[i].t)};
        bins[i].u=(struct uuid_command){.cmd=LC_UUID,.cmdsize=sizeof(bins[i].u),.uuid={1,2,3}};
        bins[i].t=(struct segment_command_64){.cmd=LC_SEGMENT_64,.cmdsize=sizeof(bins[i].t),.segname="__TEXT",.vmsize=4096*(1+i)};
    }
}
static int cmp(const void *a,const void *b){uint64_t x=*(const uint64_t*)a, y=*(const uint64_t*)b;return x<y?-1:x>y;}
static struct capture expected;
static void *worker(void *arg)
{
    (void)arg;
    for(unsigned i=0;i<45;i++) {struct capture c=grab(2);assert(!strcmp(c.lines,expected.lines));}
    return NULL;
}
int main(void)
{
    setup(); expected=grab(2);
    assert(strstr(expected.lines,"PongMetalBridge") && strstr(expected.lines,"libvulkan_freedreno"));
    unsigned long first=atomic_load(&reads);uint64_t durations[R];unsigned long readcost=0;
    for(unsigned i=0;i<R;i++){
        unsigned long before=atomic_load(&reads);uint64_t t=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        struct capture c=grab(2);durations[i]=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-t;
        assert(!strcmp(c.lines,expected.lines));readcost+=atomic_load(&reads)-before;
    }
    qsort(durations,R,sizeof(*durations),cmp);
    printf("1024 images 2 matches first=%lu Mach reads stable=%lu p50=%.1f us p95=%.1f us\n",first,readcost/R,durations[R/2]/1e3,durations[R*95/100]/1e3);
    assert(!thor_loaded_snapshot(deny,NULL));
    bins[0].u.uuid[0]=9;struct capture c=grab(2);assert(strcmp(c.lines,expected.lines));
    bins[0].u.uuid[0]=1;expected=grab(2);
    infos.infoArrayChangeTimestamp=0;
    unsigned long before=atomic_load(&reads);c=grab(2);assert(atomic_load(&reads)-before>=N);
    infos.infoArrayChangeTimestamp=8;fail_once=paths[27];c=grab(1);
    before=atomic_load(&reads);c=grab(2);assert(atomic_load(&reads)-before>=N && !strcmp(c.lines,expected.lines));
    infos.infoArrayChangeTimestamp=9;c=grab(2);
#ifdef FAST
    change_at=atomic_load(&header_calls)+2;
    before=atomic_load(&reads);c=grab(2);assert(atomic_load(&reads)-before>=N);
    fail_once=paths[27];c=grab(2);assert(!strcmp(c.lines,expected.lines));
#endif
    infos.infoArrayCount=799;c=grab(1);assert(!strstr(c.lines,"libvulkan_freedreno"));
    infos.infoArrayCount=N;
    struct dyld_image_info replacement[N];memcpy(replacement,images,sizeof(images));infos.infoArray=replacement;
    replacement[27].imageFilePath=paths[14];c=grab(1);assert(!strstr(c.lines,"PongMetalBridge"));
    infos.infoArray=images;c=grab(2);assert(!strcmp(c.lines,expected.lines));
    pthread_t threads[8];for(unsigned i=0;i<8;i++)assert(!pthread_create(&threads[i],NULL,worker,NULL));
    for(unsigned i=0;i<8;i++)assert(!pthread_join(threads[i],NULL));
    puts("UUID refresh, failed emit, zero/changed generation, partial path read, count/array replacement, 360 concurrent snapshots passed");
}
