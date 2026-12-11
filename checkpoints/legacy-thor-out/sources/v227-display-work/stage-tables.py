from pathlib import Path
import difflib,subprocess,json
w=Path(__file__).resolve().parent; root=w.parent/'v226-unified'; parentsrc=root/'device/drivers/PongAdreno'; new=w/'table-src'; new.mkdir(exist_ok=True)
def rep(s,a,b):
 if s.count(a)!=1: raise ValueError(a)
 return s.replace(a,b)
files=['ArmSmmu4K/ArmSmmu4KLive.c','ArmSmmu4K/ArmSmmu4KLive.h','submit/NativeAdrenoSmmuMemory.cpp','submit/NativeAdrenoVm.cpp']
patch=[]
for rel in files:
 p=parentsrc/rel; old=s=p.read_text()
 if rel.endswith('Live.c'):
  mark='static ArmSmmu4KStatus update(const ArmSmmu4KLiveArena *a'
  helper='''/* Publish only the changed leaf tables. The native GPU table pool is a
 * single contiguous, cacheable allocation. Its publisher can clean adjacent
 * pool pages in the same bounded 64 KiB batch used by ordinary owned memory.
 * Legacy callbacks still receive exactly one table page at a time. */
static ArmSmmu4KStatus publish_leaf_tables(const ArmSmmu4KLiveArena *a,const ArmSmmu4KResult *shape,
    const ArmSmmu4KRange *changes,size_t count,const ArmSmmu4KLiveVisibility *visibility,
    size_t max_pages,ArmSmmu4KLiveResult *r)
{
    LeafCursor cursor=EMPTY_LEAF_CURSOR;
    size_t first_page=0,pages=0,last_page=SIZE_MAX;
    for(size_t i=0;i<count;++i) {
        const uint64_t last=(changes[i].iova+(changes[i].bytes-1))>>21;
        for(uint64_t table=changes[i].iova>>21;table<=last;++table) {
            if(cursor.virtual_table==table)continue;
            ArmSmmu4KStatus status=resolve_leaf(a,shape,table<<21,&cursor,r);
            if(status)return status;
            const size_t page=cursor.table_page;
            if(last_page==page)continue;
            if(pages && page!=first_page+pages) {
                if(visibility->publish_table_page(visibility->cookie,a->mapping+first_page*512,pages*PAGE))
                    return ArmSmmu4KIoError;
                r->published_pages+=pages;
                pages=0;
            }
            if(!pages)first_page=page;
            last_page=page;
            if(++pages==max_pages) {
                if(visibility->publish_table_page(visibility->cookie,a->mapping+first_page*512,pages*PAGE))
                    return ArmSmmu4KIoError;
                r->published_pages+=pages;
                pages=0;
            }
        }
    }
    if(pages) {
        if(visibility->publish_table_page(visibility->cookie,a->mapping+first_page*512,pages*PAGE))
            return ArmSmmu4KIoError;
        r->published_pages+=pages;
    }
    return ArmSmmu4KSuccess;
}
'''
  s=rep(s,mark,helper+mark)
  s=rep(s,'unsigned map,unsigned exclusive,unsigned budget,\n    ArmSmmu4KLiveResult *r)','unsigned map,unsigned exclusive,unsigned budget,size_t publish_pages,\n    ArmSmmu4KLiveResult *r)')
  a=s.index('    /* Sorted changes reach leaf pages in order,');b=s.index('    /* A map of leaves',a)
  s=s[:a]+'''    /* The validated changes are disjoint and sorted. When their page count
     * fills the full virtual span there are no holes. Publishing visits the
     * leaf tables only, so scatter in the mapped data pages is immaterial. */
    const uint64_t first_va=changes[0].iova;
    const ArmSmmu4KRange *last_change=&changes[change_count-1];
    const uint64_t last_va=last_change->iova+(last_change->bytes-1);
    const int dense_pages=(last_va-first_va)/PAGE+1==changed;
    const ArmSmmu4KRange dense={first_va,0,changed*PAGE,0,0,0};
    status=publish_leaf_tables(a,&shape,dense_pages?&dense:changes,dense_pages?1:change_count,visibility,publish_pages,r);
    if(status!=ArmSmmu4KSuccess)goto poisoned;
'''+s[b:]
  s=rep(s,'before,count,0,change,1,map,0,budget,r);','before,count,0,change,1,map,0,budget,1,r);')
  s=rep(s,'unsigned exclusive,unsigned budget,ArmSmmu4KLiveResult *r)\n{','unsigned exclusive,unsigned budget,size_t publish_pages,ArmSmmu4KLiveResult *r)\n{')
  s=rep(s,'peer,changes,change_count,map,exclusive,budget,r);','peer,changes,change_count,map,exclusive,budget,publish_pages,r);')
  s=rep(s,'visibility,changes,change_count,map,0,budget,r);','visibility,changes,change_count,map,0,budget,1,r);')
  s=rep(s,'visibility,changes,change_count,1,1,budget,r);','visibility,changes,change_count,1,1,budget,1,r);')
  s+='''\nArmSmmu4KStatus ArmSmmu4KLiveUpdateContextBatchRuns(const ArmSmmu4KIo *io,unsigned bank,
    const ArmSmmu4KContextConfig *context,const ArmSmmu4KLiveRegion *lower,
    const ArmSmmu4KLiveRegion *upper,unsigned change_upper,const ArmSmmu4KLiveVisibility *visibility,
    const ArmSmmu4KRange *changes,size_t count,unsigned map,unsigned exclusive,unsigned budget,ArmSmmu4KLiveResult *r)
{
    return update_context(io,bank,context,lower,upper,change_upper,visibility,changes,count,map,exclusive,budget,
        ArmSmmu4KMaxPublishPages,r);
}
'''
 if rel.endswith('Live.h'):
  tag='#ifdef __cplusplus\n}\n#endif'
  s=rep(s,tag,'''/* Opt-in for a single contiguous CPU/physical table pool with uniform cache
 * attributes. The callback accepts 1..16 adjacent pages and returns success
 * only after every page is visible. The exclusivity proof for map=1 is the
 * same as LiveMapContextBatchExclusive; other callers pass exclusive=0. */
enum {ArmSmmu4KMaxPublishPages=16};
ArmSmmu4KStatus ArmSmmu4KLiveUpdateContextBatchRuns(const ArmSmmu4KIo *,unsigned bank,
    const ArmSmmu4KContextConfig *,const ArmSmmu4KLiveRegion *lower,
    const ArmSmmu4KLiveRegion *upper,unsigned change_upper,
    const ArmSmmu4KLiveVisibility *,const ArmSmmu4KRange *changes,size_t count,
    unsigned map,unsigned exclusive,unsigned poll_budget,ArmSmmu4KLiveResult *);\n'''+tag)
 if rel.endswith('SmmuMemory.cpp'):
  s=rep(s,'!page || bytes!=4096 ||','!page || !bytes || (bytes&4095) || bytes>ArmSmmu4KMaxPublishPages*4096u ||')
 if rel.endswith('Vm.cpp'):
  a=s.index('    status=exclusive?');b=s.index('    if(status)',a)
  s=s[:a]+'''    status=ArmSmmu4KLiveUpdateContextBatchRuns(&io_,streams_->bank,context_,lower.arena?&lower:nullptr,
        high.arena?&high:nullptr,upper,&visibility_[upper],changes,spans,1,exclusive,budget_,&update);
'''+s[b:]
  s=rep(s,'status=ArmSmmu4KLiveUpdateContextBatch(&io_,','status=ArmSmmu4KLiveUpdateContextBatchRuns(&io_,')
  s=rep(s,'&visibility_[upper],ranges_,spans,0,budget_,&update);','&visibility_[upper],ranges_,spans,0,0,budget_,&update);')
 q=new/rel;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(s)
 path='drivers/PongAdreno/'+rel
 patch.extend(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+path,'b/'+path))
(w/'002-batch-contiguous-table-visibility.patch').write_text(''.join(patch))
