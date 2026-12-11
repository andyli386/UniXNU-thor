#include <assert.h>
#include <stdio.h>
#include <inttypes.h>
#include "../candidate/swipe_watch.h"
#include "../candidate/return_tail.h"
static unsigned backgrounds,starts,ends;
static void show(const char *stage,const struct return_tail *s,uint64_t t,void *arg) {
    (void)arg;
    if (!strcmp(stage,"background")) ++backgrounds;
    if (!strcmp(stage,"down")) ++starts;
    if (!strcmp(stage,"window-end")) ++ends;
    printf("%s %" PRIu64 " %u %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",stage,t,s->app_pid,s->app_name,s->down,s->up,s->frame_at,s->swap);
}
int main(void) {
    char line[8192],*rest;
    struct return_tail s={0};
    uint64_t t=0;
    while (fgets(line,sizeof(line),stdin)) {
        t=strtoull(line,&rest,10);
        assert(t && *rest=='\t');
        return_line(&s,rest+1,t,show,NULL);
        return_tick(&s,t,show,NULL);
    }
    return_tick(&s,t+5500000,show,NULL);
    fprintf(stderr,"backgrounds=%u down=%u windows_ended=%u\n",backgrounds,starts,ends);
}
