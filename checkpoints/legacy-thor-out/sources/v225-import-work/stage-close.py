from pathlib import Path
import json,difflib,hashlib,subprocess
work=Path(__file__).resolve().parent
base=work.parent/'v224-unified'
rel=Path('device/drivers/PongAdreno/submit/NativeAdrenoUserClient.cpp')
original=(base/rel).read_text();s=original
a='    if(entry->unreleasable) {noteFreeRefused(entry->imported,entry->handle,kIOReturnBusy);return kIOReturnBusy;}'
b='''    // A failed ordinary VM completion left this import detached from the GPU.
    // Close can take that existing reference for its out-of-gate retry.
    const bool stagedImport=close_descriptor==&entry->closeDescriptor &&
        entry->closeDescriptor && entry->imported && entry->unreleasable && !entry->mapped_state;
    if(entry->unreleasable && !stagedImport) {noteFreeRefused(entry->imported,entry->handle,kIOReturnBusy);return kIOReturnBusy;}'''
assert s.count(a)==1;s=s.replace(a,b)
a='    if(close_descriptor)release=entry->memory.releaseCloseDescriptorInto(close_descriptor);'
b='    if(stagedImport)release=kIOReturnSuccess;\n    else if(close_descriptor)release=entry->memory.releaseCloseDescriptorInto(close_descriptor);'
assert s.count(a)==1;s=s.replace(a,b)
a='        if(!entry || !entry->closeDescriptor)continue;'
b='''        // A partial releaseAll may not have reached an ordinary failed import.
        // Its handle still owns the retry until close stages that slot.
        if(!entry || entry->used || !entry->closeDescriptor)continue;'''
assert s.count(a)==1;s=s.replace(a,b)
(work/rel).write_text(s)
patch=work/'0002-adopt-detached-failed-import-on-close.patch'
patch.write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/'+str(rel),'b/'+str(rel))))
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
report=base/'build-tree/build/pong-adreno/build-report.json'
cmd=next(c for c in json.loads(report.read_bytes())['commands'] if any(x.endswith('/'+rel.name) for x in c))
def build(f,out):
 args=cmd.copy();args[args.index('-c')+1]=str(f);args[args.index('-o')+1]=str(out)
 args+=['-iquote',str((base/rel).parent)];subprocess.run(args,check=True)
pack=report.parent/'NativeAdrenoUserClient.o';baseline=work/'NativeAdrenoUserClient-baseline.o';candidate=work/'NativeAdrenoUserClient-candidate.o'
build(base/rel,baseline);assert sha(baseline)==sha(pack)
build(work/rel,candidate);assert sha(candidate)!=sha(pack)
x=dict(patch=sha(patch),object_baseline=sha(baseline),object_candidate=sha(candidate));print(json.dumps(x,indent=2));(work/'independent-close.json').write_text(json.dumps(x,indent=2)+'\n')
