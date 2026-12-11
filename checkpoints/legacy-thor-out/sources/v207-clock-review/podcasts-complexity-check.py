"""Count predicate evaluations in the source's end-pass tile-index lookup. Device timings are not measured."""
from pathlib import Path
import json,hashlib
d=Path(__file__).resolve().parents[1]
r=d/'v194-gpu-cellular-candidate/runtime-build/rust-recovery'
src=(r/'translator/crates/metal2vulkan-runtime/src/render.rs').read_text()
assert 'let after = dispatches.iter().filter(|d| d.after == index + 1);' in src
assert 'order.extend(after.map(|dispatch| (&dispatch.shadows, None, true)));' in src
f=(d/'v206-metal-analysis/candidate/NativeBridgeMetalFrontend.mm').read_text()
assert 'dispatchThreadsPerTile:(MTLSize)size' in f and 'tile shaders are not supported' in f
for n in [8,16,32,64,128]:
 dlist=list(range(1,n+1))
 visits=0; emitted=[]
 for i in range(n):
  for after in dlist:
   visits+=1
   if after==i+1:emitted.append(after)
 assert visits==n*n and emitted==dlist
 print(f"head_instances={n}, tile_dispatches={n}, predicate_visits={visits}, emitted={len(emitted)}")
print("The v207 Objective-C front end refuses tile dispatches, hence D=0 on that entry point.")
