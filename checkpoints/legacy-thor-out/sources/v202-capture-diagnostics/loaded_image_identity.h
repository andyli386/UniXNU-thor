/* Observe the local task's loaded renderer libraries from a diagnostics thread.
 * No dyld calls or loader callbacks while enumerating or writing observations.
 */
#ifndef THOR_LOADED_IMAGE_IDENTITY_H
#define THOR_LOADED_IMAGE_IDENTITY_H
#include <mach/mach.h>
#include <mach-o/dyld_images.h>
#include <mach-o/loader.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <uuid/uuid.h>
#include <unistd.h>

typedef bool (*thor_loaded_emit)(void *, const char *);
enum { thor_identity_slots = 8 };
struct thor_loaded_image {
    uintptr_t address;
    uint64_t text_vmaddr, text_bytes;
    uuid_t uuid;
    char path[224];
};
struct thor_loaded_state {
    uint64_t next_ms, generation;
    uintptr_t array;
    uint32_t array_count;
    struct thor_loaded_image saved[thor_identity_slots];
    size_t count;
    bool scanned;
};
struct thor_loaded_view {
    uintptr_t array;
    uint64_t generation;
    uint32_t count;
};
static inline bool thor_loaded_read(uintptr_t address, void *out, size_t bytes)
{
    vm_size_t received = 0;
    return address && bytes && address <= UINTPTR_MAX - bytes &&
           vm_read_overwrite(mach_task_self(), (vm_address_t)address, bytes,
                             (vm_address_t)out, &received) == KERN_SUCCESS && received == bytes;
}
static inline bool thor_loaded_view(struct thor_loaded_view *view)
{
    task_dyld_info_data_t di = {0};
    mach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;
    struct dyld_all_image_infos infos = {0};
    const size_t required = offsetof(struct dyld_all_image_infos, infoArrayChangeTimestamp) +
                            sizeof(infos.infoArrayChangeTimestamp);
    if (task_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&di, &count) != KERN_SUCCESS ||
        di.all_image_info_size < required ||
        !thor_loaded_read((uintptr_t)di.all_image_info_addr, &infos, required) ||
        infos.version < 15 || !infos.infoArray || !infos.infoArrayCount || infos.infoArrayCount > 8192) return false;
    view->array = (uintptr_t)infos.infoArray;
    view->count = infos.infoArrayCount;
    view->generation = infos.infoArrayChangeTimestamp;
    return true;
}
static inline bool thor_loaded_path(uintptr_t address, char *out, size_t capacity)
{
    size_t used = 0;
    while (used < capacity) {
        /* 4K never crosses an actual page boundary on either 4K or 16K hosts. */
        size_t chunk = 4096 - (address & 4095);
        if (chunk > capacity - used) chunk = capacity - used;
        if (!thor_loaded_read(address,out + used,chunk)) return false;
        if (memchr(out + used,0,chunk)) return true;
        address += chunk;
        used += chunk;
    }
    return false;
}
static inline bool thor_loaded_read_commands(struct thor_loaded_image *img)
{
    struct mach_header_64 mh;
    if (!thor_loaded_read(img->address,&mh,sizeof(mh)) || mh.magic!=MH_MAGIC_64 ||
        mh.filetype!=MH_DYLIB || mh.ncmds > 4096 || mh.sizeofcmds > 1024*1024 ||
        img->address > UINTPTR_MAX-sizeof(mh)-mh.sizeofcmds) return false;
    uintptr_t at=img->address+sizeof(mh), end=at+mh.sizeofcmds;
    bool uuid=false,text=false;
    for (uint32_t n=0; n<mh.ncmds; ++n) {
        struct load_command lc;
        if (end-at < sizeof(lc) || !thor_loaded_read(at,&lc,sizeof(lc)) ||
            lc.cmdsize < sizeof(lc) || lc.cmdsize > end-at) return false;
        if (lc.cmd==LC_UUID) {
            struct uuid_command u;
            if (lc.cmdsize < sizeof(u) || !thor_loaded_read(at,&u,sizeof(u))) return false;
            memcpy(img->uuid,u.uuid,sizeof(img->uuid));
            uuid=!uuid_is_null(img->uuid);
        } else if (lc.cmd==LC_SEGMENT_64) {
            struct segment_command_64 seg;
            if (lc.cmdsize < sizeof(seg) || !thor_loaded_read(at,&seg,sizeof(seg))) return false;
            if (!strncmp(seg.segname,"__TEXT",sizeof(seg.segname)) && seg.fileoff==0 && seg.vmsize) {
                img->text_vmaddr=seg.vmaddr;img->text_bytes=seg.vmsize;text=true;
            }
        }
        if (uuid && text) return true;
        at+=lc.cmdsize;
    }
    return false;
}
static inline bool thor_loaded_scan(const struct thor_loaded_view *first,
                                    struct thor_loaded_image *found, size_t *number)
{
    *number=0;
    for (uint32_t low=0;low<first->count;) {
        struct dyld_image_info group[32];
        size_t take=first->count-low;
        if (take>32) take=32;
        if (!thor_loaded_read(first->array+(size_t)low*sizeof(*group),group,take*sizeof(*group))) return false;
        for (size_t i=0;i<take;i++) {
            char path[224];
            if (!thor_loaded_path((uintptr_t)group[i].imageFilePath,path,sizeof(path))) continue;
            const char *base=strrchr(path,'/');
            base=base ? base+1 : path;
            if (strcmp(base,"PongMetalBridge.dylib") && strcmp(base,"libvulkan_freedreno.dylib")) continue;
            if (*number==thor_identity_slots) return false;
            struct thor_loaded_image *img=&found[*number];
            memset(img,0,sizeof(*img));img->address=(uintptr_t)group[i].imageLoadAddress;
            memcpy(img->path,path,strlen(path)+1);
            if (!thor_loaded_read_commands(img)) return false;
            ++*number;
        }
        low+=(uint32_t)take;
    }
    struct thor_loaded_view after;
    return thor_loaded_view(&after) && after.array==first->array &&
           after.count==first->count && after.generation==first->generation;
}
static inline bool thor_loaded_report(const struct thor_loaded_image *img,thor_loaded_emit emit,void *ctx)
{
    char id[37],line[384];
    uuid_unparse_upper(img->uuid,id);
    int n=snprintf(line,sizeof(line),"IMAGE load=0x%llx text_vmaddr=0x%llx text_bytes=0x%llx uuid=%s path=%s\n",
        (unsigned long long)img->address,(unsigned long long)img->text_vmaddr,
        (unsigned long long)img->text_bytes,id,img->path);
    return n>0 && (size_t)n<sizeof(line) && emit(ctx,line);
}
static inline void thor_loaded_tick(struct thor_loaded_state *s,uint64_t now_ms,thor_loaded_emit emit,void *ctx)
{
    if (now_ms<s->next_ms) return;
    s->next_ms=now_ms+10000;
    struct thor_loaded_view view;
    if (!thor_loaded_view(&view) || (s->scanned && view.generation &&
        s->array==view.array && s->generation==view.generation && s->array_count==view.count)) return;
    struct thor_loaded_image found[thor_identity_slots];
    size_t count=0;
    if (!thor_loaded_scan(&view,found,&count)) return;
    for (size_t i=0;i<count;++i) {
        bool seen=false;
        for (size_t j=0;j<s->count;++j)
            if (s->saved[j].address==found[i].address && !uuid_compare(s->saved[j].uuid,found[i].uuid) &&
                !strcmp(s->saved[j].path,found[i].path)) {seen=true;break;}
        if (!seen && !thor_loaded_report(&found[i],emit,ctx)) return;
    }
    memcpy(s->saved,found,count*sizeof(*found));s->count=count;
    s->array=view.array;s->generation=view.generation;s->array_count=view.count;s->scanned=true;
}
static inline bool thor_loaded_snapshot(thor_loaded_emit emit,void *ctx)
{
    struct thor_loaded_view view;
    struct thor_loaded_image found[thor_identity_slots];size_t count=0;
    if (!thor_loaded_view(&view) || !thor_loaded_scan(&view,found,&count)) return false;
    for (size_t i=0;i<count;++i)
        if (!thor_loaded_report(&found[i],emit,ctx)) return false;
    return true;
}
#endif
