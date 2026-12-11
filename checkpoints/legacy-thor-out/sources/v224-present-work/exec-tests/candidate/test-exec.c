#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MAXPATHLEN 1024
#define THOR_METAL_POOL_DIR "/private/var/testpool"
#undef CAST_USER_ADDR_T
#define CAST_USER_ADDR_T(e) (e)
#define UIO_SYSSPACE 1
#define TRUE 1
struct nameidata { struct { size_t cn_namelen; char *cn_nameptr; } ni_cnd; };
struct image_params {
    struct nameidata *ip_ndp;
    char *ip_vp;
    size_t ip_argspace, ip_strspace, ip_envc;
    char *ip_strendp, *ip_endargv;
};
static unsigned thor_metal_pool_ready, thor_metal_pool_tried;
static bool software_policy;
static int copy_error, path_error, calls, fail_call;
static bool pongThorSoftwareDisplay(void) { return software_policy; }
static int vn_getpath(char *v, char *p, int *n) {
    if (path_error) return path_error;
    assert(strlen(v) + 1 < (unsigned)*n);
    strcpy(p, v);
    return 0;
}
static int exec_add_user_string(struct image_params *ip, const char *s, int space, int counts) {
    assert(space==1 && counts==1);
    ++calls;
    if (copy_error || calls==fail_call) return copy_error?copy_error:7;
    size_t n = strlen(s) + 1;
    assert(ip->ip_strspace >= n && ip->ip_argspace >= n);
    memcpy(ip->ip_strendp,s,n);
    ip->ip_strendp += n;
    ip->ip_argspace -= n;
    ip->ip_strspace -= n;
    return 0;
}
#include "test-exec-function.inc"
static char data[700];
static const char key[]="CA_DISABLE_ASYNCHRONOUS=1";
static const char metal[]="DYLD_LIBRARY_PATH=" THOR_METAL_POOL_DIR;
static struct nameidata nd;
static struct image_params i;
static unsigned tests;
static void setup(bool software, bool ready, unsigned tried, const char *key) {
    software_policy=software;thor_metal_pool_ready=ready;thor_metal_pool_tried=tried;
    copy_error=path_error=calls=fail_call=0;
    nd=(struct nameidata){.ni_cnd={sizeof("backboardd")-1,"backboardd"}};
    i=(struct image_params){&nd,"/usr/libexec/backboardd",400,400,0,data,data};
    if(key) {
        size_t n=strlen(key)+1;
        memcpy(data,key,n);i.ip_strendp+=n;i.ip_envc++;
    }
}
static void check(const char *wanted, int err, int ptr, int marks) {
    size_t a=i.ip_argspace,s=i.ip_strspace,c=i.ip_envc;
    char *p=i.ip_strendp;
    assert(thor_backboard_display_exec(&i,ptr)==err);
    assert(thor_metal_pool_tried==(unsigned)marks);
    if(wanted) {
        size_t n=strlen(wanted)+1;
        assert(a-i.ip_argspace==n+(unsigned)ptr && s-i.ip_strspace==n);
        assert(i.ip_envc==c+1 && i.ip_strendp-p==(int)n && !strcmp(wanted,p));
    } else assert(i.ip_argspace==a && i.ip_strspace==s && i.ip_envc==c && i.ip_strendp==p);
    tests++;
}
int main(void) {
    for (int ptr=4;ptr<=8;ptr+=4) {
        setup(true,false,0,"PATH=/bin");check(key,0,ptr,0);check(NULL,0,ptr,0);
        setup(true,false,0,NULL);check(key,0,ptr,0);
        setup(true,false,1,NULL);check(key,0,ptr,1);
        setup(true,true,0,NULL);check(key,0,ptr,0);
        setup(true,false,0,"CA_DISABLE_ASYNCHRONOUS=0");check(NULL,0,ptr,0);
        setup(true,false,0,"CA_DISABLE_ASYNCHRONOUS_LONG=1");check(key,0,ptr,0);
        setup(true,false,0,NULL);i.ip_vp="/tmp/backboardd";check(NULL,0,ptr,0);
        setup(true,false,0,NULL);path_error=5;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);i.ip_vp=NULL;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);i.ip_ndp=NULL;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);nd.ni_cnd.cn_nameptr="otherprocX";check(NULL,0,ptr,0);
        setup(true,false,0,NULL);i.ip_argspace=sizeof(key)+2*ptr-1;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);i.ip_strspace=sizeof(key)-1;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);i.ip_argspace=sizeof(key)+2*ptr;i.ip_strspace=sizeof(key);check(key,0,ptr,0);
        setup(true,false,0,NULL);memcpy(i.ip_strendp,"BAD",3);i.ip_strendp+=3;check(NULL,0,ptr,0);
        setup(true,false,0,NULL);copy_error=7;check(NULL,7,ptr,0);
        setup(false,false,0,NULL);check(NULL,0,ptr,0);
        setup(false,true,0,NULL);check(metal,0,ptr,1);
        setup(false,true,0,"PATH=/bin");check(metal,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS_LONG=1");check(metal,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=0");check(metal,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=1");check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+sizeof(key)+3*ptr;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+sizeof(key)+3*ptr-1;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)+sizeof(key)-1;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)+sizeof(key);check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+2*ptr;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+2*ptr-1;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);fail_call=1;check(NULL,7,ptr,1);
        setup(false,true,0,NULL);fail_call=2;check(metal,0,ptr,1);assert(calls==1);
        setup(false,true,0,NULL);i.ip_vp="/tmp/backboardd";check(NULL,0,ptr,0);
        setup(false,true,0,NULL);i.ip_vp=NULL;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);i.ip_ndp=NULL;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);memcpy(i.ip_strendp,"BAD",3);i.ip_strendp+=3;check(NULL,0,ptr,0);
        setup(false,true,1,NULL);check(NULL,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=0");check(metal,0,ptr,1);assert(!strcmp(data,"CA_DISABLE_ASYNCHRONOUS=0"));check(NULL,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=1");check(metal,0,ptr,1);assert(!strcmp(data,"CA_DISABLE_ASYNCHRONOUS=1"));
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal);check(metal,0,ptr,1);assert(calls==1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)-1;check(NULL,0,ptr,0);

        setup(false,true,0,"DYLD_LIBRARY_PATH=/custom");check(NULL,0,ptr,0);
    }
    printf("PASS %u exec-route tests\n",tests);
}
