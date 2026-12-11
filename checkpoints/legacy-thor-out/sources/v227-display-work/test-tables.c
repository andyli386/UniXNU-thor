#include "ArmSmmu4KLive.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include <libkern/OSCacheControl.h>
enum {P=4096,N=16384,CAP=103,ITER=60};
static const uint64_t base=0x3c000000;
typedef struct {ArmSmmu4KLiveArena a; ArmSmmu4KLiveState s; ArmSmmu4KLiveRegion r; ArmSmmu4KContextConfig c; ArmSmmu4KLiveVisibility v; ArmSmmu4KIo io; int calls,bytes,max,fail,corrupt,measure,tlb,single,fail_tlb; unsigned hits[CAP];} Fixture;
extern ArmSmmu4KStatus OldArmSmmu4KLiveUpdateContextBatch(const ArmSmmu4KIo *,unsigned,const ArmSmmu4KContextConfig *,const ArmSmmu4KLiveRegion *,const ArmSmmu4KLiveRegion *,unsigned,const ArmSmmu4KLiveVisibility *,const ArmSmmu4KRange *,size_t,unsigned,unsigned,ArmSmmu4KLiveResult *);
static int publish(void*arg,volatile uint64_t*addr,size_t bytes){
 Fixture*f=arg;assert(bytes>=P && bytes<=(f->single?P:P*16) && bytes%P==0);
 size_t page=(addr-f->a.mapping)/512;assert(page+bytes/P<=f->a.capacity_pages);
 if(++f->calls==f->fail)return 1;
 for(size_t i=0;i<bytes/P;i++){assert(!f->hits[page+i]);f->hits[page+i]=1;}
 if(f->corrupt && f->calls==1)addr[1]^=0x1000;
 if(f->measure)sys_dcache_flush((void *)addr,bytes);
 f->bytes+=(int)bytes;if((int)bytes>f->max)f->max=(int)bytes;return 0;
}
static void reset(Fixture*f){memset(f->hits,0,sizeof(f->hits));f->calls=f->bytes=f->max=f->tlb=0;}
static void init(Fixture*f,int single,int whole){
 memset(f,0,sizeof(*f));void *pool=0;assert(!posix_memalign(&pool,P,CAP*P));memset(pool,0,CAP*P);
 f->a=(ArmSmmu4KLiveArena){{32,40,0x10000000,96*512},base,96ull*2*1024*1024,0,pool,CAP,0,0};
 assert(!ArmSmmu4KLivePrepare(&f->a,&f->s));f->c.lower=&f->a.config;f->c.lower_tables=&f->s.tables;f->r=(ArmSmmu4KLiveRegion){&f->a,&f->s,0,0};f->v=(ArmSmmu4KLiveVisibility){f,publish};f->io.cookie=f;f->single=single;
 if(!whole){f->s.generation=1;f->s.context_offset=0x8000;}
}
static void done(Fixture*f){free((void*)f->a.mapping);}
ArmSmmu4KStatus ArmSmmu4KObserveOwnedContext(const ArmSmmu4KIo *io,unsigned bank,const ArmSmmu4KContextConfig *c,ArmSmmu4KProgramResult*r){(void)io;(void)bank;(void)c;memset(r,0,sizeof(*r));r->context_offset=0x8000;return ArmSmmu4KSuccess;}
ArmSmmu4KStatus ArmSmmu4KSynchronizeOwnedContext(const ArmSmmu4KIo *io,unsigned bank,const ArmSmmu4KContextConfig*c,unsigned budget,ArmSmmu4KProgramResult*r){(void)bank;(void)c;(void)budget;(void)r;Fixture*f=io->cookie;assert(f->calls);f->tlb++;return f->fail_tlb?ArmSmmu4KTimeout:ArmSmmu4KSuccess;}
ArmSmmu4KStatus ArmSmmu4KSyncContextTlb(const ArmSmmu4KIo *io,uint64_t offset,unsigned asid,unsigned all,unsigned budget,ArmSmmu4KProgramResult*r){(void)asid;(void)budget;(void)r;assert(offset==0x8000&&!all);Fixture*f=io->cookie;assert(f->calls);f->tlb++;return f->fail_tlb?ArmSmmu4KTimeout:ArmSmmu4KSuccess;}
ArmSmmu4KStatus ArmSmmu4KSyncContextTlbPages(const ArmSmmu4KIo *io,uint64_t offset,unsigned asid,const ArmSmmu4KRange*x,size_t n,unsigned budget,ArmSmmu4KProgramResult*r){(void)x;(void)n;return ArmSmmu4KSyncContextTlb(io,offset,asid,0,budget,r);}
static ArmSmmu4KStatus update(Fixture*f,const ArmSmmu4KRange*x,size_t n,unsigned map,ArmSmmu4KLiveResult*r){
 f->r.ranges=map?0:x;f->r.count=map?0:n;
 if(f->single==2)return ArmSmmu4KLiveUpdateContextBatch(&f->io,0,&f->c,&f->r,0,0,&f->v,x,n,map,64,r);
 if(f->single)return OldArmSmmu4KLiveUpdateContextBatch(&f->io,0,&f->c,&f->r,0,0,&f->v,x,n,map,64,r);
 return ArmSmmu4KLiveUpdateContextBatchRuns(&f->io,0,&f->c,&f->r,0,0,&f->v,x,n,map,0,64,r);
}
static void pair(const ArmSmmu4KRange*x,size_t n,int whole,const char*name){
 Fixture a,b;init(&a,1,whole);init(&b,0,whole);ArmSmmu4KLiveResult ar,br;
 for(int map=1;map>=0;map--){
  reset(&a);reset(&b);assert(!update(&a,x,n,map,&ar));assert(!update(&b,x,n,map,&br));
  assert(!memcmp((void*)a.a.mapping,(void*)b.a.mapping,CAP*P));
  assert(a.bytes==b.bytes && a.tlb==b.tlb && !memcmp(a.hits,b.hits,sizeof(a.hits)));
  assert(ar.descriptor_reads==br.descriptor_reads && ar.descriptor_writes==br.descriptor_writes && ar.published_pages==br.published_pages);
  assert(ar.complete && br.complete && a.s.generation==b.s.generation && !a.s.poisoned && !b.s.poisoned);
  printf("%s %s descriptor_reads=%zu descriptor_writes=%zu pages=%zu callbacks=%d->%d tlbsync=%d max_batch=%d\n",name,map?"map":"unmap",ar.descriptor_reads,ar.descriptor_writes,ar.published_pages,a.calls,b.calls,b.tlb,b.max);
 }done(&a);done(&b);
}
static uint64_t now_ns(void){return clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);}
static int cmp(const void*a,const void*b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return (x>y)-(x<y);}
int main(void){
 ArmSmmu4KRange *r=calloc(N,sizeof(*r));assert(r);
 for(int i=0;i<N;i++)r[i]=(ArmSmmu4KRange){base+(uint64_t)i*P,0x80000000ull+(((uint64_t)i*4099)%(2*N))*P,P,3,0,2};
 pair(r,N,0,"aligned-scattered");for(int i=0;i<N;i++)r[i].iova+=P;pair(r,N,0,"cross-L2-unaligned");
 ArmSmmu4KRange sparse[]={{base,0x90000000,8192,3,0,2},{base+0x2000000,0xb0000000,0x200000,3,0,2},{base+0x5000000+4096,0xa0000000,8192,3,0,2}};
 pair(sparse,3,1,"sparse-whole");pair(sparse,3,0,"sparse-partial");
 for(int old=0;old<2;old++)for(int mode=0;mode<4;mode++){
  Fixture f;init(&f,old,0);ArmSmmu4KLiveResult res;
  if(mode<2)f.fail=mode?2:1;else if(mode==2)f.corrupt=1;
  else{r[N-1].iova=r[N-2].iova;assert(update(&f,r,N,1,&res)==ArmSmmu4KOverlap && !f.calls && !res.descriptor_writes && !f.s.poisoned);r[N-1].iova+=P;done(&f);continue;}
  ArmSmmu4KStatus got=update(&f,r,N,1,&res);assert(got==(mode==2?ArmSmmu4KStateMismatch:ArmSmmu4KIoError));
  assert(f.s.poisoned && !res.complete && res.must_retain_resources && !f.tlb && f.s.generation==1);done(&f);
 }
 for(int old=0;old<=2;old++)for(int mode=0;mode<3;mode++){
  Fixture f; init(&f,old,0);ArmSmmu4KLiveResult res;
  assert(!update(&f,r,N,1,&res));assert(f.calls==(old?33:3));
  reset(&f);
  if(mode==0)f.fail=2;
  else if(mode==1)f.fail_tlb=1;
  else {
   /* This final span is still inside the data aperture, but points to a different old PA. */
   r[N-1].physical^=P;
   assert(update(&f,r,N,0,&res)==ArmSmmu4KStateMismatch && !res.descriptor_writes && !f.calls && !f.tlb && f.s.poisoned);
   r[N-1].physical^=P;done(&f);continue;
  }
  ArmSmmu4KStatus got=update(&f,r,N,0,&res);assert(got==(mode?ArmSmmu4KTimeout:ArmSmmu4KIoError));
  assert(f.s.poisoned && !res.complete && res.must_retain_resources && !res.translation_removed && f.tlb==(mode?1:0));
  int seen=f.calls;assert(update(&f,r,N,0,&res)==ArmSmmu4KArgument && seen==f.calls);
  done(&f);
 }
 puts("legacy callback ABI, broken old leaf, middle unmap publish, TLB sync failure, sticky failed context all passed");
 Fixture a,b;init(&a,1,0);init(&b,0,0);uint64_t times[2][ITER];a.measure=b.measure=1;
 for(int k=0;k<ITER+8;k++)for(int i=0;i<2;i++){
  int cand=(i+k)%2;Fixture*f=cand?&b:&a;ArmSmmu4KLiveResult res;reset(f);
  uint64_t t=now_ns();assert(!update(f,r,N,1,&res));uint64_t ns=now_ns()-t;
  if(k>=8)times[cand][k-8]=ns;reset(f);assert(!update(f,r,N,0,&res));
 }
 for(int i=0;i<2;i++){qsort(times[i],ITER,sizeof(uint64_t),cmp);printf("arm64 mac %s n=%d median_map_us=%.2f p95=%.2f\n",i?"runs":"v226",ITER,times[i][ITER/2]/1000.,times[i][ITER*95/100]/1000.);}
 done(&a);done(&b);free(r);puts("all assertions passed");
}
