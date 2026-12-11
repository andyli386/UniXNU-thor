from pathlib import Path
s = Path('base/ArmSmmu4KLive.c').read_text()
signature = """static ArmSmmu4KStatus leaf_index(const ArmSmmu4KLiveArena *a,
    const ArmSmmu4KResult *shape,uint64_t va,LeafCursor *cursor,size_t *index,ArmSmmu4KLiveResult *r)"""
assert s.count(signature)==2
pos=s.index(signature)
end=s.index('/* The changed leaves',pos)
s=s[:pos]+'''static ArmSmmu4KStatus resolve_leaf(const ArmSmmu4KLiveArena *a,
    const ArmSmmu4KResult *shape,uint64_t va,LeafCursor *cursor,ArmSmmu4KLiveResult *r);

/* In a large buffer nearly every leaf shares the already validated upper
 * descriptors with its predecessor. Keep that lookup at the call site. */
static inline __attribute__((always_inline)) ArmSmmu4KStatus leaf_index(const ArmSmmu4KLiveArena *a,
    const ArmSmmu4KResult *shape,uint64_t va,LeafCursor *cursor,size_t *index,ArmSmmu4KLiveResult *r)
{
    if(cursor->virtual_table!=(va>>21)) {
        ArmSmmu4KStatus status=resolve_leaf(a,shape,va,cursor,r);
        if(status!=ArmSmmu4KSuccess)return status;
    }
    *index=cursor->table_page*512+((va>>12)&511);
    return ArmSmmu4KSuccess;
}
'''+s[end:]
pos=s.index(signature)
end=s.index('    size_t page=0;',pos)
s=s[:pos]+'''static ArmSmmu4KStatus resolve_leaf(const ArmSmmu4KLiveArena *a,
    const ArmSmmu4KResult *shape,uint64_t va,LeafCursor *cursor,ArmSmmu4KLiveResult *r)
{
'''+s[end:]
old='''    *cursor=(LeafCursor){virtual_table,page};
    *index=page*512+((va>>12)&511);'''
assert s.count(old)==1
s=s.replace(old,'''    *cursor=(LeafCursor){va>>21,page};''')
old='''    if(map || before!=changes || count!=change_count) {'''
assert s.count(old)==1
s=s.replace(old,'''    /* With an empty old software description a map also expects zero
     * everywhere. The physical PTE preflight below still proves it. */
    if(map ? count!=0 : (before!=changes || count!=change_count)) {''')
Path('candidate/ArmSmmu4KLive.c').write_text(s)
