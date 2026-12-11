from pathlib import Path
import subprocess,re
w=Path(__file__).resolve().parent
p=w/'translator/crates/metal2vulkan-runtime/src'
b=(w/'candidate-bench.rs').read_text()
a=b.index('#[path=');e=b.index('\nconst MIB:',a)
native=b[a:e].replace('mod real_pool {','mod memory {').replace('const KEPT_EMPTY_BLOCKS:', 'pub(super) const KEPT_EMPTY_BLOCKS:')
tests=(p/'tests/memory.rs').read_text()
extra='mod extra { use crate::memory::{Pool,KEPT_EMPTY_BLOCKS}; use std::time::Instant;\n'
for name in ['pooled_blocks_place_until_full_and_two_empty_blocks_are_kept','dedicated_blocks_take_no_other_placement_and_free_with_their_resource','room_is_a_pooled_block_s_free_range_at_the_largest_alignment_asked']:
 start=tests.index('fn '+name)
 snippet=tests[start:tests.index('\n}',start)+2]
 extra+='#[test]\n'+snippet+'\n'
extra+='}\n'
source='#![allow(dead_code)]\n'+native+'\n#[path="'+str(p/'tests/pool_room.rs')+'"]mod pool_room;\n'+extra
(w/'pool-actual.rs').write_text(source)
rust='/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc'
subprocess.run([rust,'--edition=2024','--test','-O',str(w/'pool-actual.rs'),'-o',str(w/'pool-actual')],check=True)
r=subprocess.run([str(w/'pool-actual')],text=True,capture_output=True,timeout=60)
(w/'pool-actual.log').write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);r.check_returncode()
