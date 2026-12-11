from pathlib import Path
import difflib,json,hashlib,subprocess
work=Path(__file__).resolve().parent
base=work.parent/'v224-unified'
rel=Path('device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp')
src=(base/rel).read_text()
candidate=src
edits=[
('    bool unwiringImport_=false; // At most one ordinary import unwires outside the gate per connection.', '    unsigned pendingImportUnwires_=0; // One per detached live BO. Protected by g.lock.'),
('while(unwiringImport_)IOLockSleep(g.lock,&unwiringImport_,THREAD_UNINT);','while(pendingImportUnwires_)IOLockSleep(g.lock,&pendingImportUnwires_,THREAD_UNINT);'),
('connection->core_->collectFreedPages(&freed,connection->unwiringImport_?nullptr:&retiredImport);','connection->core_->collectFreedPages(&freed,&retiredImport);'),
('connection->unwiringImport_=true;','++connection->pendingImportUnwires_;'),
('            connection->unwiringImport_=false;\n            IOLockWakeup(g.lock,&connection->unwiringImport_,false);','            if(--connection->pendingImportUnwires_==0)\n                IOLockWakeup(g.lock,&connection->pendingImportUnwires_,false);')]
for a,b in edits:
 assert candidate.count(a)==1
 candidate=candidate.replace(a,b)
file=work/rel;file.parent.mkdir(exist_ok=True,parents=True);file.write_text(candidate)
patch=work/'0001-keep-overlapping-import-unwires-outside-gpu-gate.patch'
patch.write_text(''.join(difflib.unified_diff(src.splitlines(True),candidate.splitlines(True),'a/'+str(rel),'b/'+str(rel))))
p=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
report=base/'build-tree/build/pong-adreno/build-report.json'
cmd=next(c for c in json.loads(report.read_bytes())['commands'] if any(x.endswith('/'+rel.name) for x in c))
def build(f,out):
 args=cmd.copy()
 args[args.index('-c')+1]=str(f);args[args.index('-o')+1]=str(out)
 args+=['-iquote',str((base/rel).parent)]
 subprocess.run(args,check=True)
pack=report.parent/'NativeAdrenoPublish.o'
baseline=work/'NativeAdrenoPublish-baseline.o';out=work/'NativeAdrenoPublish-candidate.o'
build(base/rel,baseline)
assert p(baseline)==p(pack),'baseline object and release differ'
build(file,out)
assert p(out)!=p(pack)
result=dict(patch=p(patch),source_baseline=p(base/rel),source_candidate=p(file),object_baseline=p(pack),object_candidate=p(out))
print(json.dumps(result,indent=2))
(work/'independent-arm64.json').write_text(json.dumps(result,indent=2)+'\n')
