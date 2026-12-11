from pathlib import Path
import difflib,hashlib,subprocess,json
w=Path(__file__).resolve().parent
b=w.parent/'v209-metal-shadows'
rel=Path('translator/crates/metal2vulkan-runtime/src/memory.rs')
for name in ('translator','rust-package','pong-metal-input','scanout-convert-v187-original.air','build-final.py','target'):
    if not (w/name).exists():
        subprocess.run(['cp','-cRp',str(b/name),str(w/name)],check=True)
s=(b/rel).read_text()
old='''        let block_size = match dedicated {
            true => size,
            false => lock(memory).next_block_bytes(pool, size),
        };
        if fit == Fit::Pooled {
            if let Some(placement) =
                lock(memory).place_pooled(device, pool, (size, align), addressed, class)?
            {
                return Ok(placement);
            }
        }'''
new='''        let block_size = if fit == Fit::Pooled {
            let mut memory = lock(memory);
            if let Some(placement) =
                memory.place_pooled(device, pool, (size, align), addressed, class)?
            {
                return Ok(placement);
            }
            // Only a pooled miss needs to scan the blocks to size a new one.
            if dedicated { size } else { memory.next_block_bytes(pool, size) }
        } else {
            size
        };'''
assert s.count(old)==1
t=s.replace(old,new)
start=t.index('    let (lacking, maker) = {',t.index('pub(super) fn keep_room('))
end=t.index('\n}',start)
t=t[:start]+'''    let mut pools = lock(memory);
    let Ok(kept) = pools.kept(device) else {
        return;
    };
    let maker = pools.maker();
    for pool in kept {
        // A previous allocation ran without the lock. Check this pool's current
        // size and free space just before asking the driver to wire a new block.
        let bytes = pools.next_block_bytes(pool, 1);
        if pools.pool(pool.0, pool.1).has_room(bytes / 2) {
            continue;
        }
        let addressed = (pool.0 == Holds::Buffers).then_some(counts);
        drop(pools);
        let made = maker.make(device, pool.1, bytes, addressed);
        pools = lock(memory);
        let Ok(block) = made else {
            continue;
        };
        if pools.pool(pool.0, pool.1).has_room(bytes / 2) {
            let what = "made a pooled block and freed it at once, its pool having room";
            pools.say_block(what, &block);
            drop(pools);
            // SAFETY: nothing is placed in the block, which no command reads.
            unsafe { block.release(device) };
            pools = lock(memory);
            continue;
        }
        pools.add_block(pool, block, bytes, false, 0);
    }'''+t[end:]
# Match the release tree's Rust style without formatting unrelated existing lines.
t=t.replace('if dedicated { size } else { memory.next_block_bytes(pool, size) }','if dedicated {\n                size\n            } else {\n                memory.next_block_bytes(pool, size)\n            }')
(w/rel).write_text(t)
(w/'01-place-before-growth.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),t.splitlines(True),fromfile='a/'+str(rel),tofile='b/'+str(rel))))
print(hashlib.sha256(s.encode()).hexdigest(),hashlib.sha256(t.encode()).hexdigest())
