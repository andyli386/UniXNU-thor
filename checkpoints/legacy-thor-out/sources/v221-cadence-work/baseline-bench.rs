#![allow(dead_code)]
use std::sync::{Arc,Barrier,Mutex,MutexGuard};
use std::sync::atomic::{AtomicBool,AtomicU64,Ordering::SeqCst};
use std::collections::VecDeque;
use std::thread;
#[path="/__THOR_ARCHIVE__/THOR_OUT/v209-metal-shadows/translator/crates/metal2vulkan-runtime/src/range.rs"]mod range;
mod real_pool {
use std::time::{Instant,Duration};
use super::range::RangeAllocator;
const KEPT_EMPTY_BLOCKS: usize = 2;
const KEPT_EMPTY_FOR: Duration = Duration::from_secs(1);
#[derive(Debug)]
pub(super) struct Pool<T> {
    blocks: Vec<Option<PoolBlock<T>>>,
    /// The largest alignment a pooled placement asked of it so far ([`Pool::room`]).
    align: u64,
    /// The longest free range a pooled placement could take at [`Pool::align`], derived over the
    /// blocks once and held until something that can move it changes ([`Pool::room`]); `None` to
    /// derive again.
    room: Option<u64>,
    /// How many live block slots [`Pool::room`]'s derivations have walked, and how many free
    /// ranges they have visited (`tests::pool_room`).
    walked: u64,
    visited: u64,
    /// The pooled blocks added and freed so far ([`Pool::turnover`]).
    made: u64,
    freed: u64,
}

#[derive(Debug)]
struct PoolBlock<T> {
    ranges: RangeAllocator,
    dedicated: bool,
    payload: T,
    /// When it emptied, while it is empty and kept ([`Pool::release`]); `None` for a block
    /// added with nothing placed in it, kept as long as it stays empty.
    emptied: Option<Instant>,
    /// Its longest free range at its pool's [`Pool::align`], derived from its free ranges once
    /// and held until its ranges or that alignment change ([`Pool::room`]); `None` to derive
    /// again.
    longest: Option<u64>,
}

impl<T> PoolBlock<T> {
    /// Whether it is a pooled block with nothing placed in it, kept for the next placements.
    fn kept(&self) -> bool {
        !self.dedicated && self.ranges.is_empty()
    }
}

impl<T> Default for Pool<T> {
    fn default() -> Pool<T> {
        Pool {
            blocks: Vec::new(),
            align: 1,
            room: None,
            walked: 0,
            visited: 0,
            made: 0,
            freed: 0,
        }
    }
}

impl<T> Pool<T> {
    /// A place for `size` bytes aligned to `align` in a pooled block that has room: (block,
    /// offset).
    pub(super) fn place(&mut self, size: u64, align: u64) -> Option<(usize, u64)> {
        if align > self.align {
            // Every block's longest free range was derived at the smaller alignment.
            self.align = align;
            self.forget_longest();
        }
        let placed = self
            .blocks
            .iter_mut()
            .enumerate()
            .find_map(|(index, block)| {
                let block = block.as_mut().filter(|block| !block.dedicated)?;
                let offset = block.ranges.allocate(size, align)?;
                block.emptied = None;
                block.longest = None;
                Some((index, offset))
            });
        if placed.is_some() {
            self.room = None;
        }
        placed
    }

    /// Forget every longest free range held, which the pool's alignment growing can move.
    fn forget_longest(&mut self) {
        for block in self.blocks.iter_mut().flatten() {
            block.longest = None;
        }
        self.room = None;
    }

    /// Add a block of `size` bytes holding `payload`, and place `used` bytes at its start when
    /// given: the block's index.
    pub(super) fn add(&mut self, size: u64, dedicated: bool, payload: T, used: u64) -> usize {
        let mut ranges = RangeAllocator::new(0, size);
        if used > 0 {
            let at = ranges.allocate(used, 1);
            debug_assert_eq!(at, Some(0));
        }
        let block = Some(PoolBlock {
            ranges,
            dedicated,
            payload,
            emptied: None,
            longest: None,
        });
        self.made += u64::from(!dedicated);
        self.room = None;
        match self.blocks.iter().position(Option::is_none) {
            Some(index) => {
                self.blocks[index] = block;
                index
            }
            None => {
                self.blocks.push(block);
                self.blocks.len() - 1
            }
        }
    }

    /// The bytes of its pooled blocks.
    pub(super) fn pooled_bytes(&self) -> u64 {
        (self.blocks.iter().flatten())
            .filter(|block| !block.dedicated)
            .map(|block| block.ranges.len())
            .sum()
    }

    /// Whether a pooled block has room for `size` bytes at the largest alignment asked of the
    /// pool so far: whether [`Pool::room`] is that long.
    ///
    /// For a `size` above 0, which is every `size` asked -- [`keep_room`] asks half a block, and
    /// [`BLOCK_BYTES`] is capped by `maxMemoryAllocationSize`, which Vulkan requires to be at
    /// least a gibibyte -- that is the question exactly. For a `size` of 0 it is whether the pool
    /// has any room at all rather than whether it has a pooled block, which is the same answer
    /// wherever a pooled block holds a free byte.
    pub(super) fn has_room(&mut self, size: u64) -> bool {
        self.room() >= size
    }

    /// The longest free range a pooled placement could take at [`Pool::align`]: the longest over
    /// the pooled blocks, a dedicated block's free bytes counting for none.
    ///
    /// Every creation call the runtime makes asks whether its pools have room ([`keep_room`]),
    /// where each answer is the same until a placement, a block or the alignment changes it, so
    /// the pool holds the answer and derives it once: a creation that places nothing in a pool
    /// walks none of its blocks, and one that places walks the blocks but derives the longest
    /// free range of the one block whose ranges moved. Deriving per call instead walks every free
    /// range of every block per creation, which grows with the pool's history; the count that
    /// holds it to once is `tests::pool_room`.
    fn room(&mut self) -> u64 {
        if let Some(room) = self.room {
            return room;
        }
        let align = self.align;
        let (mut room, mut walked, mut visited) = (0, 0, 0);
        for block in self.blocks.iter_mut().flatten() {
            walked += 1;
            if block.dedicated {
                continue;
            }
            let longest = match block.longest {
                Some(longest) => longest,
                None => {
                    visited += block.ranges.range_count();
                    *block.longest.insert(block.ranges.longest(align))
                }
            };
            room = room.max(longest);
        }
        self.walked += walked;
        self.visited += visited;
        self.room = Some(room);
        room
    }

    /// How many live block slots the pool's derivations of [`Pool::room`] have walked, and how
    /// many free ranges they have visited.
    #[cfg(test)]
    pub(super) fn room_work(&self) -> (u64, u64) {
        (self.walked, self.visited)
    }

    /// Its live block slots, and the free ranges its pooled blocks hold: what one query of
    /// [`Pool::room`] walks and visits where it derives per call.
    #[cfg(all(test, any(m2v_gpu, m2v_cpu_icd)))]
    pub(super) fn room_per_call(&self) -> (u64, u64) {
        let live = (self.blocks.iter().flatten()).count() as u64;
        let ranges = (self.blocks.iter().flatten())
            .filter(|block| !block.dedicated)
            .map(|block| block.ranges.range_count())
            .sum();
        (live, ranges)
    }

    /// [`Pool::room`] derived now, holding nothing: what the held answer must equal.
    #[cfg(test)]
    pub(super) fn room_derived_now(&self) -> u64 {
        (self.blocks.iter().flatten())
            .filter(|block| !block.dedicated)
            .map(|block| block.ranges.longest(self.align))
            .max()
            .unwrap_or(0)
    }

    /// Whether block `index` is a live pooled block, not a dedicated one.
    fn pooled(&self, index: usize) -> bool {
        (self.blocks.get(index))
            .and_then(Option::as_ref)
            .is_some_and(|block| !block.dedicated)
    }

    /// The payload of block `index`.
    pub(super) fn payload(&self, index: usize) -> Option<&T> {
        self.blocks.get(index)?.as_ref().map(|block| &block.payload)
    }

    /// The payload of block `index`, to change.
    fn payload_mut(&mut self, index: usize) -> Option<&mut T> {
        self.blocks
            .get_mut(index)?
            .as_mut()
            .map(|block| &mut block.payload)
    }

    /// Return `[offset, offset + size)` of block `index`, at `now`. The block's payload when the
    /// block must now be freed, with whether it was a dedicated block rather than a pooled one
    /// that emptied while [`KEPT_EMPTY_BLOCKS`] other empty pooled blocks are kept: the two
    /// reasons a release frees a block, which its caller counts apart ([`FreeCause`]).
    pub(super) fn release(
        &mut self,
        index: usize,
        offset: u64,
        size: u64,
        now: Instant,
    ) -> Option<(T, bool)> {
        let block = self.blocks.get_mut(index)?.as_mut()?;
        block.ranges.free(offset, size);
        block.longest = None;
        self.room = None;
        let block = self.blocks[index].as_ref().expect("the block is live");
        if !block.ranges.is_empty() {
            return None;
        }
        let dedicated = block.dedicated;
        let kept = (self.blocks.iter().enumerate())
            .filter(|&(other, block)| other != index && block.as_ref().is_some_and(PoolBlock::kept))
            .count();
        if !dedicated && kept < KEPT_EMPTY_BLOCKS {
            if let Some(block) = self.blocks[index].as_mut() {
                block.emptied = Some(now);
            }
            return None;
        }
        Some((self.take(index)?, dedicated))
    }

    /// At `now`, the payload of the kept empty pooled block that emptied earliest, where it
    /// stayed empty for [`KEPT_EMPTY_FOR`], taken out to be freed, while another empty pooled
    /// block stays kept.
    pub(super) fn stale(&mut self, now: Instant) -> Option<T> {
        let kept = (self.blocks.iter().flatten())
            .filter(|block| block.kept())
            .count();
        if kept < 2 {
            return None;
        }
        let (index, _) = (self.blocks.iter().enumerate())
            .filter_map(|(index, block)| {
                let block = block.as_ref().filter(|block| block.kept())?;
                Some((index, block.emptied?))
            })
            .filter(|&(_, at)| now.saturating_duration_since(at) >= KEPT_EMPTY_FOR)
            .min_by_key(|&(_, at)| at)?;
        self.take(index)
    }

    /// Every kept empty pooled block's payload, taken out to be freed.
    pub(super) fn take_kept(&mut self) -> Vec<T> {
        let kept: Vec<usize> = (self.blocks.iter().enumerate())
            .filter(|(_, block)| block.as_ref().is_some_and(PoolBlock::kept))
            .map(|(index, _)| index)
            .collect();
        kept.into_iter()
            .filter_map(|index| self.take(index))
            .collect()
    }

    /// Block `index`'s payload, its slot emptied.
    fn take(&mut self, index: usize) -> Option<T> {
        let block = self.blocks.get_mut(index)?.take()?;
        self.freed += u64::from(!block.dedicated);
        self.room = None;
        Some(block.payload)
    }

    /// The pooled blocks added and freed so far.
    pub(super) fn turnover(&self) -> (u64, u64) {
        (self.made, self.freed)
    }

    /// Every block's payload, emptying the pool.
    pub(super) fn drain(&mut self) -> impl Iterator<Item = T> + '_ {
        self.room = None;
        self.blocks.drain(..).flatten().map(|block| block.payload)
    }

    /// The number of live blocks.
    #[cfg(test)]
    pub(super) fn blocks(&self) -> usize {
        self.blocks.iter().flatten().count()
    }

}
}
const MIB:u64=1024*1024;
const BLOCK:u64=64*MIB;
fn lock<T>(m:&Mutex<T>)->MutexGuard<'_,T>{m.lock().unwrap()}
#[derive(Debug,Clone,Copy,PartialEq,Eq)] enum Holds{Buffers,Images}
#[derive(Clone,Copy,PartialEq,Eq)] enum Fit{Pooled,Apart}
#[derive(Clone,Copy)]struct MemoryClass;
struct Counters;
#[derive(Clone,Copy,Debug,PartialEq,Eq)] enum MemoryKind{Device}
#[derive(Clone,Copy,Debug,PartialEq,Eq)] enum Error{OutOfMemory(MemoryKind),Other}
const OOM:Error=Error::OutOfMemory(MemoryKind::Device);
#[derive(Debug,PartialEq,Eq)]struct Placement{index:u32,size:u64}
type Key=(Holds,u32);
mod vk {pub struct MemoryRequirements{pub size:u64,pub alignment:u64,pub memory_type_bits:u32}}
#[derive(Default)]struct Pool{room:u64}
impl Pool{
 fn has_room(&mut self,n:u64)->bool{self.room>=n}
 fn add(&mut self,_:u64,_:bool,_:Block,_:u64)->usize{0}
}
struct Block{size:u64}
impl Block{unsafe fn release(self,d:&ash::Device){d.dropped.fetch_add(self.size,SeqCst);}}
mod ash {
 use super::*;
 #[derive(Default)] pub struct Device{
  pub(super) makes:Mutex<Vec<(u32,u64)>>,pub(super) errors:Mutex<VecDeque<Option<Error>>>,pub(super) dropped:AtomicU64,
  pub(super) gates:Mutex<Option<(Arc<Barrier>,Arc<Barrier>)>>,pub(super) blocked:AtomicBool,
 }
}
struct Maker{block_bytes:u64}
impl Maker{fn make(&self,d:&ash::Device,index:u32,size:u64,_:Option<&Counters>)->Result<Block,Error>{
 lock(&d.makes).push((index,size));
 let gates={lock(&d.gates).clone()};
 if index==0 && gates.is_some() && !d.blocked.swap(true,SeqCst){let (a,b)=gates.unwrap();a.wait();b.wait();}
 match lock(&d.errors).pop_front().flatten(){Some(e)=>Err(e),None=>Ok(Block{size})}
}}
#[derive(Default)]struct Memory{
 native:[real_pool::Pool<()>;2],
 types:(),unified:bool,pools:[Pool;2],kept:Vec<Key>,growth:AtomicU64,
 fail_hit:bool,release_bytes:usize,spare:Option<Block>,kept_error:bool,next:[u64;2],
}
impl Memory{
 fn new()->Self{Self{kept:vec![(Holds::Buffers,0),(Holds::Buffers,1)],next:[BLOCK;2],..Default::default()}}
 fn maker(&self)->Maker{Maker{block_bytes:BLOCK}}
 fn kept(&mut self,_:&ash::Device)->Result<Vec<Key>,Error>{if self.kept_error{Err(Error::Other)}else{Ok(self.kept.clone())}}
 fn pool(&mut self,_:Holds,i:u32)->&mut Pool{&mut self.pools[i as usize]}
 fn next_block_bytes(&self,p:Key,_:u64)->u64{self.native[p.1 as usize].pooled_bytes().max(4*MIB).min(BLOCK)}
 fn place_pooled(&mut self,_:&ash::Device,p:Key,(n,_):(u64,u64),_:Option<&Counters>,_:MemoryClass)->Result<Option<Placement>,Error>{
  let placed=self.native[p.1 as usize].place(n,4);
  Ok(placed.map(|_|Placement{index:p.1,size:n}))
 }
 fn take_spare(&mut self,_:&ash::Device,_:Key,_:u64)->Option<Block>{self.spare.take()}
 fn add_block(&mut self,p:Key,_:Block,n:u64,dedicated:bool,used:u64)->usize{if !dedicated{self.pool(p.0,p.1).room=n-used;}0}
 fn release_kept(&mut self,_:&ash::Device,_:u32)->usize{std::mem::take(&mut self.release_bytes)}
 fn placement(&self,p:Key,_:usize,_:u64,n:u64,_:bool)->Placement{Placement{index:p.1,size:n}}
 fn say_block(&self,_:&str,_:&Block){}
 fn say_placement(&self,_:&str,_:&Placement,_:Option<MemoryClass>){}
}
fn candidates(_: &(),bits:u32,_:MemoryClass,_:bool)->Vec<u32>{(0..2).filter(|i|1u32<<i&bits!=0).collect()}
mod prod{
use super::*;
fn place(
    memory: &Mutex<Memory>,
    device: &ash::Device,
    requirements: &vk::MemoryRequirements,
    class: MemoryClass,
    addressed: Option<&Counters>,
    holds: Holds,
    fit: Fit,
) -> Result<Placement, Error> {
    let size = requirements.size.max(1);
    let align = requirements.alignment.max(1);
    let (candidates, maker) = {
        let memory = lock(memory);
        let bits = requirements.memory_type_bits;
        (
            candidates(&memory.types, bits, class, memory.unified),
            memory.maker(),
        )
    };
    if candidates.is_empty() {
        return Err(Error::OutOfMemory(MemoryKind::Device));
    }
    let dedicated = fit == Fit::Apart || size > maker.block_bytes / 2;
    let mut failure = Error::OutOfMemory(MemoryKind::Device);
    for type_index in candidates {
        let pool = (holds, type_index);
        let block_size = match dedicated {
            true => size,
            false => lock(memory).next_block_bytes(pool, size),
        };
        if fit == Fit::Pooled {
            if let Some(placement) =
                lock(memory).place_pooled(device, pool, (size, align), addressed, class)?
            {
                return Ok(placement);
            }
        }
        // A dedicated image takes a spare block of its pool where one fits ([`SPARE_FOR`]); one
        // placed apart takes memory no submission has used ([`Fit`]).
        if dedicated && fit == Fit::Pooled && holds == Holds::Images && addressed.is_none() {
            let mut memory = lock(memory);
            if let Some(block) = memory.take_spare(device, pool, size) {
                let bytes = block.size;
                memory.say_block("took a spare dedicated block for an image", &block);
                let index = memory.pool(pool.0, pool.1).add(bytes, true, block, size);
                let placement = memory.placement(pool, index, 0, size, false);
                memory.say_placement("placed", &placement, Some(class));
                return Ok(placement);
            }
        }
        // The type's kept empty blocks go before a block of it fails to be made.
        let made = match maker.make(device, type_index, block_size, addressed) {
            Err(Error::OutOfMemory(_)) if lock(memory).release_kept(device, type_index) > 0 => {
                maker.make(device, type_index, block_size, addressed)
            }
            made => made,
        };
        match made {
            Ok(block) => {
                let mut memory = lock(memory);
                let index = memory.add_block(pool, block, block_size, dedicated, size);
                let placement = memory.placement(pool, index, 0, size, addressed.is_some());
                memory.say_placement("placed", &placement, Some(class));
                return Ok(placement);
            }
            Err(error @ Error::OutOfMemory(_)) => failure = error,
            Err(error) => return Err(error),
        }
    }
    Err(failure)
}
pub(super) fn keep_room(memory: &Mutex<Memory>, device: &ash::Device, counts: &Counters) {
    let (lacking, maker) = {
        let mut memory = lock(memory);
        let Ok(kept) = memory.kept(device) else {
            return;
        };
        // Room for half of the pool's next block: a growing pool keeps room for what its blocks
        // have held, rather than half of the largest block from its first encoding on.
        let sized: Vec<((Holds, u32), u64)> = (kept.into_iter())
            .map(|pool| (pool, memory.next_block_bytes(pool, 1)))
            .collect();
        let lacking: Vec<((Holds, u32), u64)> = (sized.into_iter())
            .filter(|&((holds, type_index), bytes)| {
                !memory.pool(holds, type_index).has_room(bytes / 2)
            })
            .collect();
        (lacking, memory.maker())
    };
    for (pool, bytes) in lacking {
        let addressed = (pool.0 == Holds::Buffers).then_some(counts);
        let Ok(block) = maker.make(device, pool.1, bytes, addressed) else {
            continue;
        };
        let mut memory = lock(memory);
        if memory.pool(pool.0, pool.1).has_room(bytes / 2) {
            let what = "made a pooled block and freed it at once, its pool having room";
            memory.say_block(what, &block);
            drop(memory);
            // SAFETY: nothing is placed in the block, which no command reads.
            unsafe { block.release(device) };
            continue;
        }
        memory.add_block(pool, block, bytes, false, 0);
    }
}

pub(super) fn ask(m:&Mutex<Memory>,d:&ash::Device,i:u32,n:u64,fit:Fit,holds:Holds)->Result<Placement,Error>{
 place(m,d,&vk::MemoryRequirements{size:n,alignment:1,memory_type_bits:i},MemoryClass,None,holds,fit)
}}

fn main(){
 use std::hint::black_box;
 for blocks in [1,4,16,64,256]{
  let m=Mutex::new(Memory::new());let d=ash::Device::default();
  for _ in 0..blocks {lock(&m).native[0].add(BLOCK,false,(),0);}
  let now=std::time::Instant::now();
  for _ in 0..100_000{black_box(prod::ask(&m,&d,1,black_box(4),Fit::Pooled,Holds::Buffers)).unwrap();}
  let ns=now.elapsed().as_nanos() as f64/100000.0;
  assert!(lock(&d.makes).is_empty());println!("{blocks} {ns:.2}");
 }
}
