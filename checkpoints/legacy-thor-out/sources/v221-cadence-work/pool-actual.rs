#![allow(dead_code)]
#[path="/__THOR_ARCHIVE__/THOR_OUT/v221-cadence-work/translator/crates/metal2vulkan-runtime/src/range.rs"]mod range;
mod memory {
use std::time::{Instant,Duration};
use super::range::RangeAllocator;
pub(super) const KEPT_EMPTY_BLOCKS: usize = 2;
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
#[path="/__THOR_ARCHIVE__/THOR_OUT/v221-cadence-work/translator/crates/metal2vulkan-runtime/src/tests/pool_room.rs"]mod pool_room;
mod extra { use crate::memory::{Pool,KEPT_EMPTY_BLOCKS}; use std::time::Instant;
#[test]
fn pooled_blocks_place_until_full_and_two_empty_blocks_are_kept() {
    assert_eq!(KEPT_EMPTY_BLOCKS, 2);
    let now = Instant::now();
    let mut pool: Pool<&str> = Pool::default();
    assert_eq!(pool.place(16, 16), None, "no block yet");
    let first = pool.add(256, false, "first", 100);
    assert_eq!(pool.place(100, 64), Some((first, 128)));
    assert_eq!(pool.place(100, 64), None, "full");
    let second = pool.add(256, false, "second", 200);
    let third = pool.add(256, false, "third", 256);
    assert_ne!(first, second);
    assert_eq!(pool.blocks(), 3);
    // Emptying the first block keeps it, and the second likewise: two empty blocks are kept.
    assert_eq!(pool.release(first, 0, 100, now), None);
    assert_eq!(pool.release(first, 128, 100, now), None);
    assert_eq!(pool.release(second, 0, 200, now), None);
    assert_eq!(pool.blocks(), 3);
    // Emptying the third while two are kept frees it, as a pooled block that emptied.
    assert_eq!(pool.release(third, 0, 256, now), Some(("third", false)));
    assert_eq!(pool.blocks(), 2);
    // The kept blocks serve the next requests, the first-made first; the freed slot is reused.
    assert_eq!(pool.place(256, 1), Some((first, 0)));
    assert_eq!(pool.place(256, 1), Some((second, 0)));
    let fourth = pool.add(256, false, "fourth", 1);
    assert_eq!(fourth, third, "the freed slot is reused");
    assert_eq!(pool.turnover(), (4, 1));
    let mut drained: Vec<&str> = pool.drain().collect();
    drained.sort_unstable();
    assert_eq!(drained, ["first", "fourth", "second"]);
    assert_eq!(pool.blocks(), 0);
}
#[test]
fn dedicated_blocks_take_no_other_placement_and_free_with_their_resource() {
    let mut pool: Pool<u32> = Pool::default();
    let dedicated = pool.add(1000, true, 7, 1000);
    assert_eq!(pool.place(1, 1), None, "a dedicated block is never shared");
    // Freed as dedicated, which its caller counts apart from a pooled block that emptied.
    assert_eq!(
        pool.release(dedicated, 0, 1000, Instant::now()),
        Some((7, true))
    );
    assert_eq!(pool.blocks(), 0);
}
#[test]
fn room_is_a_pooled_block_s_free_range_at_the_largest_alignment_asked() {
    let mut pool: Pool<u32> = Pool::default();
    assert!(!pool.has_room(1), "no block yet");
    pool.add(1000, true, 1, 10);
    assert!(
        !pool.has_room(1),
        "a dedicated block's free bytes are no room"
    );
    let block = pool.add(256, false, 2, 0);
    assert!(pool.has_room(256), "an empty block");
    assert_eq!(pool.place(8, 1), Some((block, 0)));
    assert!(pool.has_room(248) && !pool.has_room(249));
    // A placement aligned to 64 asks the pool's later room at 64: 192 bytes from offset 64.
    assert_eq!(pool.place(8, 64), Some((block, 64)));
    assert!(pool.has_room(128) && !pool.has_room(129));
    assert_eq!(pool.release(block, 64, 8, Instant::now()), None);
    assert!(pool.has_room(192) && !pool.has_room(193));
}
}
