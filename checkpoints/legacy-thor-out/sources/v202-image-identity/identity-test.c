#include "loaded_image_identity.h"
#include <dlfcn.h>
#include <assert.h>
struct sink { int count, bridge, turnip; uintptr_t bridge_addr,turnip_addr; };
static bool emit(void *opaque,const char *line) {
    struct sink *s=opaque;
    char *path=strstr(line," path="),*uuid=strstr(line," uuid="); assert(path && uuid);
    char id[37]; assert(sscanf(uuid," uuid=%36s",id)==1); uuid_t parsed; assert(uuid_parse(id,parsed)==0);
    size_t load=0,vmaddr=0,bytes=0;
    assert(sscanf(line,"IMAGE load=%zx text_vmaddr=%zx text_bytes=%zx",&load,&vmaddr,&bytes)==3 && bytes);
    if (strstr(path,"PongMetalBridge.dylib")) {s->bridge++;s->bridge_addr=load;}
    else if (strstr(path,"libvulkan_freedreno.dylib")) {s->turnip++;s->turnip_addr=load;}
    else assert(false);
    s->count++;fputs(line,stdout);return true;
}
int main(int argc,char **argv) {
    assert(argc==3);
    struct thor_loaded_state s={0};struct sink out={0};
    thor_loaded_tick(&s,1000,emit,&out);assert(s.scanned && !out.count);
    void *one=dlopen(argv[1],RTLD_NOW);assert(one);
    thor_loaded_tick(&s,1001,emit,&out);assert(!out.count);
    thor_loaded_tick(&s,11000,emit,&out);assert(out.count==1&&out.bridge==1);
    Dl_info first;assert(dladdr(dlsym(one,"thor_ident_fixture1"),&first)&& (uintptr_t)first.dli_fbase==out.bridge_addr);
    void *two=dlopen(argv[2],RTLD_NOW);assert(two);
    thor_loaded_tick(&s,21001,emit,&out);assert(out.count==2&&out.turnip==1);
    Dl_info second;assert(dladdr(dlsym(two,"thor_ident_fixture2"),&second)&& (uintptr_t)second.dli_fbase==out.turnip_addr);
    thor_loaded_tick(&s,31001,emit,&out);assert(out.count==2);
    struct sink repeated={0};assert(thor_loaded_snapshot(emit,&repeated));
    assert(repeated.count==2 && repeated.turnip==1 && repeated.bridge==1);
    puts("PASS delayed load, rate limit, deduplication, two actual UUIDs, exact dyld loaded addresses, snapshot replay");
    return 0;
}
