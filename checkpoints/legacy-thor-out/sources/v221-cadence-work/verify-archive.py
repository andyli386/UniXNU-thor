from pathlib import Path
import hashlib,json,subprocess,tempfile
w=Path(__file__).resolve().parent;base=w.parent/'v209-metal-shadows'
h=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
rel=Path('translator/crates/metal2vulkan-runtime/src/memory.rs')
artifact=Path('target/aarch64-apple-ios/release/libpong_metal_bridge.a')
patch=w/'01-place-before-growth.patch'
def tree(root):
 return {str(f.relative_to(root)):h(f) for d in ('translator/crates/metal2vulkan-runtime','pong-metal-input','rust-package') for f in (root/d).rglob('*') if f.is_file()}
new,old=tree(w),tree(base)
diff=sorted(k for k in old.keys()|new.keys() if new.get(k)!=old.get(k))
assert diff==[str(rel)],diff
with tempfile.TemporaryDirectory(dir=w) as temp:
 dest=Path(temp)/rel;dest.parent.mkdir(parents=True);dest.write_bytes((base/rel).read_bytes())
 subprocess.run(['patch','--batch','-p1','-i',str(patch)],cwd=temp,check=True)
 assert dest.read_bytes()==(w/rel).read_bytes()
src=json.loads((base/'final-rust-command.json').read_text())
cmd=json.loads((w/'final-rust-command.json').read_text())
assert json.loads(json.dumps(cmd).replace(str(w),str(base)))==src
build=json.loads((w/'final-rust-exit.json').read_text());assert build['exit_code']==0
report=json.loads((base/'candidate-receipt.json').read_text())
a,b=h(w/artifact),h(base/artifact)
assert b==report['rust_archive']['sha256'] and a!=b
assert 'all assertions passed' in (w/'baseline-test.log').read_text()
assert 'all assertions passed' in (w/'candidate-test.log').read_text()
assert 'test result: ok' in (w/'pool-actual.log').read_text()
arm=(w/'arm64-build.log').read_text();assert str(w/'translator/crates/metal2vulkan-runtime') in arm and 'Compiling pong-metal-bridge' in arm and any('Finished' in line and 'release' in line for line in arm.splitlines())
evidence=['harness.rs','check.py','pool-actual.log','baseline-test.log','candidate-test.log','bench.py','bench.json','trace-replay.py','timeline-replay.json','upstream-pool-tests.py']
r=dict(archive=str(w/artifact),archive_sha256=a,baseline_archive_sha256=b,bytes=(w/artifact).stat().st_size,baseline_v214_bridge_sha256=h(w.parent/'v214-unified/prepare/metal/PongMetalBridge.dylib'),patch=str(patch),patch_sha256=h(patch),source_baseline_sha256=h(base/rel),source_candidate_sha256=h(w/rel),all_source_diff=diff,compared_file_count=len(new),source_replay='pass',arm64_release=build,production_command=cmd,command_json_sha256=h(w/'final-rust-command.json'),regression_evidence={name:h(w/name) for name in evidence},bench_medians_ns=json.loads((w/'bench.json').read_text())['median'])
(w/'build.json').write_text(json.dumps(r,indent=2)+'\n')
print(a,build,len(new))
