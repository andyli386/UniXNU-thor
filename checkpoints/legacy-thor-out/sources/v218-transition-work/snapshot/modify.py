from pathlib import Path
p=Path('candidate/loaded_image_identity.h')
s=p.read_text().replace('static inline bool thor_loaded_read(uintptr_t', '''/* Only scan results from a stable, nonzero dyld generation may be reused.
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
static inline bool thor_loaded_read(uintptr_t''')
s=s.replace('char *out, size_t capacity)\n{','char *out, size_t capacity, bool *fault)\n{').replace('if (!thor_loaded_read(address,out + used,chunk)) return false;','''if (!thor_loaded_read(address,out + used,chunk)) {
            *fault = true;
            return false;
        }''')
st=s.index('static inline bool thor_loaded_scan')
s=s[:st]+'''/* 1 means matched, 0 is a non-target and -1 is an invalid target.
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
'''+s[s.index('    for (uint32_t low=0;',st):]
st=s.index('            char path[224];');en=s.index('\n        }',st)
s=s[:st]+'''            struct thor_loaded_image *image = *number < thor_identity_slots ? &found[*number] : NULL;
            int result = thor_loaded_entry(&group[i], image, &fault);
            if (result < 0) return false;
            if (!result) continue;
            if (indices) indices->slots[*number] = low + (uint32_t)i;
            ++*number;'''+s[en:]
st=s.index('    return thor_loaded_view(&after)');en=s.index('\n}',st)
s=s[:st]+'''    if (!thor_loaded_view(&after) || !thor_loaded_same_view(first, &after)) return false;
    if (indices && !fault) {
        indices->view = after;
        indices->count = *number;
    }
    return true;'''+s[en:]
s=s.replace('thor_loaded_scan(&view,found,&count)) return;','thor_loaded_scan(&view,found,&count,NULL)) return;')
st=s.index('static inline bool thor_loaded_snapshot(')
s=s[:st]+'''static inline bool thor_loaded_scan_indices(const struct thor_loaded_indices *indices,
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
'''
p.write_text(s)
