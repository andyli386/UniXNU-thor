#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <mach/mach.h>
#include <unistd.h>

static unsigned nc,nr,mode;
static uintptr_t queried[24],reads[24];
static int mock_mincore(void *p,size_t n,char *v)
{
    assert(p && n && nc<24); queried[nc++]=(uintptr_t)p;
    if(mode==1) return -1;
    *v=mode==2?MINCORE_INCORE:0;
    if (mode!=5 && mode!=6 && nr && (reads[nr-1]&~(uintptr_t)(n-1))==(uintptr_t)p)
        *v=MINCORE_INCORE;
    return 0;
}
static kern_return_t mock_read(vm_map_read_t task,vm_address_t addr,vm_size_t n,
    vm_address_t out,vm_size_t *copied)
{
    assert(task==mach_task_self() && addr && n==1 && nr<24 && out);
    reads[nr++]=addr;*copied=mode==4?0:1;
    return mode==3?KERN_PROTECTION_FAILURE:KERN_SUCCESS;
}
#define GENERAL_PAGES_UNIT 1
#ifndef LIVE_PAGES
#define mincore mock_mincore
#define vm_read_overwrite mock_read
#endif
#include "candidate/general_prefetch223.m"
static void reset(unsigned m){nc=nr=0;mode=m;}
int main(void)
{
  char path[]="/tmp/thor-general-XXXXXX";int fd=mkstemp(path);assert(fd>=0);
  assert(ftruncate(fd,5563)==0);
  size_t pg=(size_t)getpagesize();
  struct general_reads s={0};
#ifdef LIVE_PAGES
  void *p=mmap(NULL,0x40000,PROT_READ,MAP_PRIVATE|MAP_ANON,-1,0);assert(p!=MAP_FAILED);
  read_general_code((uintptr_t)p,pg,&s);
  assert(s.pages>0 && s.cold==s.warmed && s.failed==0);
  printf("live self-read %u/%u/%u/%u\n",s.pages,s.cold,s.warmed,s.failed);
  s=(struct general_reads){0};read_general_resource(path,pg,&s);
  assert(s.pages==(5563+pg-1)/pg && s.failed==0);
  printf("live readonly file %u/%u/%u/%u\n",s.pages,s.cold,s.warmed,s.failed);
  munmap(p,0x40000);
#else
  for (size_t page=4096;page<=16384;page*=4) for(unsigned skew=0;skew<page;skew+=4096)
  for(unsigned m=0;m<=5;m++) {
    reset(m);s=(struct general_reads){0};
    read_general_code(0x100000+skew,page,&s);
    assert(s.pages>=3 && s.pages<=10);
    assert(nr<=s.pages);
    if(m==1) assert(nr==0 && s.failed==s.pages);
    else if(m==2) assert(!s.cold && !s.warmed && !s.failed && nr==0);
    else {
        assert(nr==s.pages && s.cold==s.pages);
        if(m==0) assert(s.warmed==s.pages && !s.failed);
        else assert(s.failed==s.pages && !s.warmed);
        for(unsigned a=0;a<nr;a++)for(unsigned b=0;b<a;b++)
            assert(reads[a]/page!=reads[b]/page);
    }
  }
  reset(2);s=(struct general_reads){0};read_general_resource(path,pg,&s);
  assert(!s.failed && s.pages==(5563+pg-1)/pg && !nr);
  assert(ftruncate(fd,5564)==0);s=(struct general_reads){0};read_general_resource(path,pg,&s);
  assert(!s.pages && s.failed==1);
  assert(unlink(path)==0);s=(struct general_reads){0};read_general_resource(path,pg,&s);
  assert(!s.pages && s.failed==1);
  printf("PASS 30 geometry/residency/failure combinations and missing/wrong-size resources\n");
#endif
  close(fd);unlink(path);return 0;
}
