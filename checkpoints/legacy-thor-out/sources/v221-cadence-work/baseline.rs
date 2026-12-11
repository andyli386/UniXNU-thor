#![allow(dead_code)]
use std::sync::{Arc,Barrier,Mutex,MutexGuard};
use std::sync::atomic::{AtomicBool,AtomicU64,Ordering::SeqCst};
use std::collections::VecDeque;
use std::thread;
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
 types:(),unified:bool,pools:[Pool;2],kept:Vec<Key>,growth:AtomicU64,
 fail_hit:bool,release_bytes:usize,spare:Option<Block>,kept_error:bool,next:[u64;2],
}
impl Memory{
 fn new()->Self{Self{kept:vec![(Holds::Buffers,0),(Holds::Buffers,1)],next:[BLOCK;2],..Default::default()}}
 fn maker(&self)->Maker{Maker{block_bytes:BLOCK}}
 fn kept(&mut self,_:&ash::Device)->Result<Vec<Key>,Error>{if self.kept_error{Err(Error::Other)}else{Ok(self.kept.clone())}}
 fn pool(&mut self,_:Holds,i:u32)->&mut Pool{&mut self.pools[i as usize]}
 fn next_block_bytes(&self,p:Key,_:u64)->u64{self.growth.fetch_add(1,SeqCst);self.next[p.1 as usize]}
 fn place_pooled(&mut self,_:&ash::Device,p:Key,(n,_):(u64,u64),_:Option<&Counters>,_:MemoryClass)->Result<Option<Placement>,Error>{
  if self.fail_hit{return Err(Error::Other)}
  let slot=self.pool(p.0,p.1);
  if slot.room<n{return Ok(None)} slot.room-=n;Ok(Some(Placement{index:p.1,size:n}))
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
fn p(n:u64,i:u32)->Result<Placement,Error>{Ok(Placement{index:i,size:n})}
fn test_foreground(candidate:bool){
 let m=Mutex::new(Memory::new());let d=ash::Device::default();
 lock(&m).pools[0].room=BLOCK;
 for _ in 0..1024{assert_eq!(prod::ask(&m,&d,1,4096,Fit::Pooled,Holds::Buffers),p(4096,0));}
 assert_eq!(lock(&m).growth.load(SeqCst),if candidate{0}else{1024}); assert!(lock(&d.makes).is_empty());
 println!("existing pool 1024 hits, size scans={}",lock(&m).growth.load(SeqCst));
 assert_eq!(prod::ask(&m,&d,2,32*MIB,Fit::Pooled,Holds::Buffers),p(32*MIB,1));
 assert_eq!(&*lock(&d.makes),&[(1,BLOCK)]);assert_eq!(lock(&m).pools[1].room,32*MIB);
 assert_eq!(prod::ask(&m,&d,2,33*MIB,Fit::Pooled,Holds::Images),p(33*MIB,1));
 assert_eq!(lock(&d.makes).last().unwrap(),&(1,33*MIB));
 assert_eq!(prod::ask(&m,&d,1,1,Fit::Apart,Holds::Images),p(1,0));
 assert_eq!(lock(&d.makes).last().unwrap(),&(0,1));let n=lock(&d.makes).len();
 lock(&m).spare=Some(Block{size:40*MIB});
 assert_eq!(prod::ask(&m,&d,2,33*MIB,Fit::Pooled,Holds::Images),p(33*MIB,1));assert_eq!(lock(&d.makes).len(),n);
 assert_eq!(prod::ask(&m,&d,0,1,Fit::Pooled,Holds::Buffers),Err(OOM));
 let m=Mutex::new(Memory::new());*lock(&d.errors)=VecDeque::from([Some(OOM),None]);lock(&m).release_bytes=1;
 assert_eq!(prod::ask(&m,&d,1,1,Fit::Pooled,Holds::Buffers),p(1,0));
 assert_eq!(&lock(&d.makes)[n..],&[(0,BLOCK),(0,BLOCK)]);
 let m=Mutex::new(Memory::new());*lock(&d.errors)=VecDeque::from([Some(OOM),None]);
 assert_eq!(prod::ask(&m,&d,3,8,Fit::Pooled,Holds::Buffers),p(8,1));
 lock(&m).fail_hit=true;assert_eq!(prod::ask(&m,&d,2,8,Fit::Pooled,Holds::Buffers),Err(Error::Other));
}
fn test_race(same:bool,candidate:bool){
 let m=Arc::new(Mutex::new(Memory::new()));let d=Arc::new(ash::Device::default());
 if same {lock(&m).kept.truncate(1);}
 let gates=(Arc::new(Barrier::new(2)),Arc::new(Barrier::new(2)));
 *lock(&d.gates)=Some(gates.clone());
 let (mc,dc)=(m.clone(),d.clone());
 let worker=thread::spawn(move||prod::keep_room(&mc,&dc,&Counters));
 gates.0.wait();
 let i=if same{0}else{1};assert_eq!(prod::ask(&m,&d,1<<i,8*MIB,Fit::Pooled,Holds::Buffers),p(8*MIB,i));
 gates.1.wait();worker.join().unwrap();
 let discarded=d.dropped.load(SeqCst);
 assert_eq!(discarded,if same||!candidate{BLOCK}else{0});
 assert_eq!(lock(&m).pools[i as usize].room,56*MIB);
 println!("worker paused wiring pool 0, foreground pool {i}: Vulkan allocations={} discarded_bytes={discarded}",lock(&d.makes).len());
}
fn test_worker(){
 let m=Mutex::new(Memory::new());let d=ash::Device::default();
 *lock(&d.errors)=VecDeque::from([Some(OOM),None]);prod::keep_room(&m,&d,&Counters);
 assert_eq!(lock(&m).pools[0].room,0);assert_eq!(lock(&m).pools[1].room,BLOCK);
 prod::keep_room(&m,&d,&Counters);assert_eq!(lock(&d.makes).len(),3);
 prod::keep_room(&m,&d,&Counters);assert_eq!(lock(&d.makes).len(),3);
 lock(&m).kept_error=true;prod::keep_room(&m,&d,&Counters);assert_eq!(lock(&d.makes).len(),3);
}
fn main(){let candidate=std::env::args().any(|v|v=="candidate");test_foreground(candidate);test_race(false,candidate);test_race(true,candidate);test_worker();println!("all assertions passed");}
