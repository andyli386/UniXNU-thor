from pathlib import Path
import json,hashlib,os
p=Path(__file__).resolve().parent.parent; a=p/'v209-metal-shadows'; b=p/'v221-cadence-work';e=p/'v221-unified/prepare/evidence'; changed='translator/crates/metal2vulkan-runtime/src/memory.rs'
def inventory(root,paths):
    records={}
    for path in paths:
        for dirpath,dirs,files in os.walk(root/path):
            dirs[:]=sorted(x for x in dirs if x not in {'.git','target','__pycache__'})
            for name in sorted(files):
                f=Path(dirpath)/name
                records[str(f.relative_to(root))]=hashlib.sha256(f.read_bytes()).hexdigest()
    return records

def stamp(i):
    return hashlib.sha256(json.dumps(i,sort_keys=True,separators=(',',':')).encode()).hexdigest()
paths=('rust-package','translator','pong-metal-input')
first,second=inventory(a,paths),inventory(b,paths)
assert first.keys()==second.keys()
diff=[f for f in sorted(first) if first[f]!=second[f]]
assert diff==[changed],diff
assert (a/'scanout-convert-v187-original.air').read_bytes()==(b/'scanout-convert-v187-original.air').read_bytes()
side=p/'v159-metal-staging'; absolute=inventory(side,('translator/crates/metal2vulkan',))
front=p/'v214-unified/prepare/metal'
record=dict(compared_files=len(first),original_snapshot=stamp(first),candidate_snapshot=stamp(second),changes={changed:dict(before=first[changed],after=second[changed])},shader_sha256=hashlib.sha256((a/'scanout-convert-v187-original.air').read_bytes()).hexdigest(),cargo_absolute_dependency=dict(path=str(side/'translator/crates/metal2vulkan'),files=len(absolute),source_digest=stamp(absolute)),frontend_object=hashlib.sha256((front/'candidate.o').read_bytes()).hexdigest())
(e/'combined-rust-inputs.json').write_text(json.dumps(record,indent=2)+'\n')
print(record)
