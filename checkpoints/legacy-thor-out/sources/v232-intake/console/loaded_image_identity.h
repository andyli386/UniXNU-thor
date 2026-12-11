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
/* Only scan results from a stable, nonzero dyld generation may be reused.
 * Cache indices, never identity fields: every stack rereads the actual image,
 * path, Mach-O UUID and __TEXT range before it emits an IMAGE record. */
struct thor_loaded_indices {
    struct thor_loaded_view view;
    size_t count;
    uint32_t slots[thor_identity_slots];
};
static inline bool thor_loaded_same_view(const struct thor_loaded_view *a,
                                         const struct thor_loaded_view *b)
{
    return a->array == b->array && a->count == b->count && a->generation == b->generation;
}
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
static inline bool thor_loaded_path(uintptr_t address, char *out, size_t capacity, bool *fault)
{
    size_t used = 0;
    while (used < capacity) {
        /* 4K never crosses an actual page boundary on either 4K or 16K hosts. */
        size_t chunk = 4096 - (address & 4095);
        if (chunk > capacity - used) chunk = capacity - used;
        if (!thor_loaded_read(address,out + used,chunk)) {
            *fault = true;
            return false;
        }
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
/* 1 means matched, 0 is a non-target and -1 is an invalid target.
 * A temporarily unreadable path is skipped as before, but the full scan may
 * not seed the cache since it may have missed an image. */
static inline int thor_loaded_entry(const struct dyld_image_info *entry,
                                    struct thor_loaded_image *image, bool *fault)
{
    char path[224];
    if (!thor_loaded_path((uintptr_t)entry->imageFilePath, path, sizeof(path), fault)) return 0;
    const char *name = strrchr(path, '/');
    name = name ? name + 1 : path;
    if (strcmp(name, "PongMetalBridge.dylib") && strcmp(name, "libvulkan_freedreno.dylib")) return 0;
    if (!image) return -1;
    memset(image, 0, sizeof(*image));
    image->address = (uintptr_t)entry->imageLoadAddress;
    memcpy(image->path, path, strlen(path) + 1);
    return thor_loaded_read_commands(image) ? 1 : -1;
}
static inline bool thor_loaded_scan(const struct thor_loaded_view *first,
                                    struct thor_loaded_image *found, size_t *number,
                                    struct thor_loaded_indices *indices)
{
    *number=0;
    bool fault=false;
    for (uint32_t low=0;low<first->count;) {
        struct dyld_image_info group[32];
        size_t take=first->count-low;
        if (take>32) take=32;
        if (!thor_loaded_read(first->array+(size_t)low*sizeof(*group),group,take*sizeof(*group))) return false;
        for (size_t i=0;i<take;i++) {
            struct thor_loaded_image *image = *number < thor_identity_slots ? &found[*number] : NULL;
            int result = thor_loaded_entry(&group[i], image, &fault);
            if (result < 0) return false;
            if (!result) continue;
            if (indices) indices->slots[*number] = low + (uint32_t)i;
            ++*number;
        }
        low+=(uint32_t)take;
    }
    struct thor_loaded_view after;
    if (!thor_loaded_view(&after) || !thor_loaded_same_view(first, &after)) return false;
    if (indices && !fault) {
        indices->view = after;
        indices->count = *number;
    }
    return true;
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
    if (!thor_loaded_scan(&view,found,&count,NULL)) return;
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
static inline bool thor_loaded_scan_indices(const struct thor_loaded_indices *indices,
                                            struct thor_loaded_image *found)
{
    for (size_t i = 0; i < indices->count; ++i) {
        struct dyld_image_info entry;
        uintptr_t at = indices->view.array + indices->slots[i] * sizeof(entry);
        bool fault = false;
        if (!thor_loaded_read(at, &entry, sizeof(entry)) ||
            thor_loaded_entry(&entry, &found[i], &fault) != 1) return false;
    }
    struct thor_loaded_view after;
    return thor_loaded_view(&after) && thor_loaded_same_view(&indices->view, &after);
}
static inline bool thor_loaded_snapshot(thor_loaded_emit emit,void *ctx)
{
    /* Never hold the lock across Mach or file operations. Concurrent captures
     * fall back to a local full scan instead of waiting for another writer. */
    static struct thor_loaded_indices cached;
    static unsigned char busy;
    struct thor_loaded_indices local = {0};
    struct thor_loaded_view view;
    struct thor_loaded_image found[thor_identity_slots];
    if (!thor_loaded_view(&view)) return false;
    if (view.generation && !__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) {
        local = cached;
        __atomic_clear(&busy, __ATOMIC_RELEASE);
    }
    size_t count = 0;
    if (local.view.generation && thor_loaded_same_view(&local.view, &view) &&
        thor_loaded_scan_indices(&local, found)) {
        count = local.count;
    } else {
        /* A generation change during the indexed pass requires a fresh view. */
        if (local.view.generation && thor_loaded_same_view(&local.view, &view) &&
            !thor_loaded_view(&view)) return false;
        local.view.generation = 0;
        if (!thor_loaded_scan(&view, found, &count, &local)) return false;
        if (local.view.generation && !__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) {
            cached = local;
            __atomic_clear(&busy, __ATOMIC_RELEASE);
        }
    }
    for (size_t i=0;i<count;++i)
        if (!thor_loaded_report(&found[i],emit,ctx)) return false;
    return true;
}
#endif
