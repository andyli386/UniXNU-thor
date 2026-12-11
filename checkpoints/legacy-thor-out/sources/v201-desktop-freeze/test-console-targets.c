#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define THOR_CONSOLE_V172_STAGE_PATH "/private/var/thor-console-v201/libpong-console-v201.dylib"
static unsigned thor_console_v172_ready, thor_console_v172_tried;
static int vn_getpath(const char *p,char *buf,int *n){
    if((int)strlen(p)>=*n) return -1;
    strcpy(buf,p);return 0;
}
struct namei{struct{size_t cn_namelen;}ni_cnd;};
struct image {struct namei*ip_ndp;const char*ip_vp;size_t ip_argspace,ip_strspace;};
static int exercise(const char *name, const char *path, bool any,
                    size_t limit,size_t argspace,size_t strspace){
    struct namei nd={{strlen(name)}};
    struct image state={&nd,path,argspace,strspace},*imgp=&state;
    char env[256]="existing.ui";
    size_t used=strlen(env),size=limit;
#include "console-targets-test.inc"
    return strstr(env,":" THOR_CONSOLE_V172_STAGE_PATH)!=NULL;
}
int main(void){
    const char *n[]={"runningboardd","backboardd","SpringBoard"};
    const char *p[]={"/usr/libexec/runningboardd","/usr/libexec/backboardd","/System/Library/CoreServices/SpringBoard.app/SpringBoard"};
    for(unsigned i=0;i<3;++i) assert(!exercise(n[i],p[i],true,256,256,256));
    thor_console_v172_ready=1;
    for(unsigned i=0;i<3;++i){
        assert(!exercise(n[i],"/other/path",true,256,256,256));
        assert(!exercise("other",p[i],true,256,256,256));
        assert(!exercise(n[i],p[i],false,256,256,256));
        assert(!exercise(n[i],p[i],true,12,256,256));
        assert(!exercise(n[i],p[i],true,256,12,256));
        assert(!exercise(n[i],p[i],true,256,256,12));
        assert(!exercise(n[i],NULL,true,256,256,256));
        assert(exercise(n[i],p[i],true,256,256,256));
        assert(!exercise(n[i],p[i],true,256,256,256));
    }
    assert(thor_console_v172_tried==7);
    puts("30 eligibility, bounds and repeat-exec checks passed");
}
