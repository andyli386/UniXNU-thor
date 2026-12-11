#include <assert.h>
#include <stdio.h>
#include <inttypes.h>
#include "swipe_watch.h"
struct seen { unsigned n[4],last; uint64_t event,contact,when; };
static void observed(enum swipe_reason r,const struct swipe_monitor *s,uint64_t when,void *arg)
{
    struct seen *o=arg; ++o->n[r]; o->last=r; o->event=s->event; o->contact=s->contact; o->when=when;
}
static void touch(struct swipe_stream *s,struct seen *o,unsigned type,uint64_t now,unsigned id,unsigned x,unsigned y)
{
    char l[220];int n=snprintf(l,sizeof(l),"PONG INPUT[41]: Pong Touch: edge type=%u event_us=%" PRIu64 " finger=0 contact=%u x=%u y=%u sent=1\n",type,now,id,x,y);
    for (int i=0;i<n;i++)swipe_bytes(s,l+i,1,observed,o);
}
static void sample(struct swipe_stream *s,struct seen *o,uint64_t now,unsigned swap)
{
    char l[180];int n=snprintf(l,sizeof(l),"THOR GPU V183: owner=backboardd now_us=%" PRIu64 " swap=%u phase=2\n",now,swap);
    swipe_bytes(s,l,n,observed,o);
}
static void gesture(struct swipe_stream *s,struct seen *o,uint64_t now,unsigned id,int dir)
{
    touch(s,o,1,now,id,dir>0?100:50000,41100);
    touch(s,o,3,now+50000,id,dir>0?40100:10000,41512);
}
int main(int argc,char **argv)
{
    struct swipe_stream s={0};struct seen o={0};
    sample(&s,&o,1000000,12);
    touch(&s,&o,1,1100000,21,1500,41000);touch(&s,&o,3,1170000,21,1500,41000);
    touch(&s,&o,1,1200000,22,1500,41000);touch(&s,&o,3,1270000,22,1500,52000);
    gesture(&s,&o,1350000,23,1);gesture(&s,&o,1500000,24,1); assert(!o.last);
    gesture(&s,&o,1650000,25,-1);assert(o.n[1]==1 && o.event==1700000);
    gesture(&s,&o,1800000,26,1);
    sample(&s,&o,4100000,12);swipe_tick(&s.watch,4300000,observed,&o);
    assert(o.n[2]==1 && !o.n[3]);
    gesture(&s,&o,4450000,27,-1);assert(o.n[1]==1);
    s=(struct swipe_stream){0};o=(struct seen){0};
    sample(&s,&o,1000000,12);gesture(&s,&o,1200000,1,1);gesture(&s,&o,1400000,2,-1);
    gesture(&s,&o,1600000,3,1);sample(&s,&o,3000000,19);swipe_tick(&s.watch,4100000,observed,&o);
    assert(o.n[1]==1 && !o.n[2] && !o.n[3]);
    s=(struct swipe_stream){0};o=(struct seen){0};
    gesture(&s,&o,1000000,1,1);swipe_discontinuity(&s);
    gesture(&s,&o,1100000,2,-1);assert(!o.last);
    gesture(&s,&o,1200000,3,1);gesture(&s,&o,1300000,4,-1);
    swipe_tick(&s.watch,4000000,observed,&o);assert(o.n[1]==1 && o.n[3]==1);
    assert(argc==2); FILE *f=fopen(argv[1],"rb");assert(f);char line[2048];
    s=(struct swipe_stream){0};o=(struct seen){0};
    while(fgets(line,sizeof(line),f)){
        unsigned seconds,fraction;
        if(sscanf(line,"[ %u.%u]",&seconds,&fraction)!=2 || seconds<699)continue;
        swipe_bytes(&s,line,strlen(line),observed,&o);
        if(seconds<=800) swipe_tick(&s.watch,(uint64_t)seconds*1000000+fraction,observed,&o);
    }
    fclose(f);
    printf("real DCA tail armed_count=%u event_us=%" PRIu64 " first_pair_contact=%" PRIu64 " stalled=%u gap=%u\n",o.n[1],o.event,o.contact,o.n[2],o.n[3]);
    assert(o.n[1]==1 && o.contact==26 && !o.n[2] && !o.n[3]);
    assert(s.watch.repeated && s.watch.contact==27 && s.watch.swap==7378);
    sample(&s,&o,707569000,7378);swipe_tick(&s.watch,707569000,observed,&o);
    sample(&s,&o,708569000,7378);swipe_tick(&s.watch,708569000,observed,&o);
    sample(&s,&o,709069000,7378);swipe_tick(&s.watch,709069000,observed,&o);
    assert(o.n[2]==1 && o.contact==27 && o.event==706339665 && o.n[3]==0);
    printf("real tail plus consecutive heartbeat with no new swap: event=%" PRIu64 " reason=%u contact=%" PRIu64 "\n",o.event,o.last,o.contact);
    puts("synthetic and live fragmented capture regressions passed");
}
