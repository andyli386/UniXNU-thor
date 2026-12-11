use std::{
    alloc::{GlobalAlloc, Layout, System},
    cell::Cell,
    collections::HashSet,
    hint::black_box,
    sync::{Arc, Weak},
    time::Instant,
};
#[derive(PartialEq,Eq)]
struct ShadowCopies(u32);
#[derive(Clone)]
struct ShadowUse { copies: Arc<ShadowCopies> }
struct PassLayout { attachments: Vec<ShadowUse> }
struct InstanceShadows { shadows: Vec<ShadowUse> }
fn attachment_shadows(layout: &PassLayout, reached: bool, drawn: Option<()>, instance: Option<()>) -> Vec<ShadowUse> {
    assert!(reached && drawn.is_none() && instance.is_none());
    layout.attachments.clone()
}

thread_local! {
    static LINEAR_OPS: Cell<usize> = const { Cell::new(0) };
    static HASH_OPS: Cell<usize> = const { Cell::new(0) };
    static TRACK_ALLOCS: Cell<bool> = const { Cell::new(false) };
    static ALLOCS: Cell<usize> = const { Cell::new(0) };
}
fn linear_eq(a: &Arc<ShadowCopies>, b: &Arc<ShadowCopies>) -> bool {
    LINEAR_OPS.with(|n| n.set(n.get() + 1));
    Arc::ptr_eq(a,b)
}
struct Allocations;
unsafe impl GlobalAlloc for Allocations {
    unsafe fn alloc(&self,l:Layout)->*mut u8 {
        TRACK_ALLOCS.with(|enabled| if enabled.get() { ALLOCS.with(|n| n.set(n.get()+1)); });
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self,p:*mut u8,l:Layout) { unsafe { System.dealloc(p,l) } }
    unsafe fn realloc(&self,p:*mut u8,l:Layout,n:usize)->*mut u8 {
        TRACK_ALLOCS.with(|enabled| if enabled.get() { ALLOCS.with(|c| c.set(c.get()+1)); });
        unsafe { System.realloc(p,l,n) }
    }
}
#[global_allocator] static ALLOCATOR: Allocations = Allocations;
type Gather = fn(&PassLayout, &[InstanceShadows])->Vec<Arc<ShadowCopies>>;

#[path="translator/crates/metal2vulkan-runtime/src/key_hash.rs"] mod key_hash;
use key_hash::KeyMap;
mod old {
use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    for used in used {
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &used.copies)) {
            shadows.push(Arc::clone(&used.copies));
        }
    }
    shadows
}
}
mod old_count {
use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    for used in used {
        if !shadows.iter().any(|had| linear_eq(had, &used.copies)) {
            shadows.push(Arc::clone(&used.copies));
        }
    }
    shadows
}
}
fn input(ids: &[usize], attachments: usize, group: usize) -> (PassLayout,Vec<InstanceShadows>,Vec<Arc<ShadowCopies>>) {
    let pool:Vec<_>=(0..ids.iter().max().map_or(0,|n|n+1)).map(|_|Arc::new(ShadowCopies(7))).collect();
    let uses=|ids:&[usize]| ids.iter().map(|&i|ShadowUse{copies:Arc::clone(&pool[i])}).collect();
    let (top,tail)=ids.split_at(attachments);
    (PassLayout{attachments:uses(top)},tail.chunks(group).map(|chunk|InstanceShadows{shadows:uses(chunk)}).collect(),pool)
}
fn timing(f:Gather,layout:&PassLayout,groups:&[InstanceShadows],inner:usize)->u128 {
    let start=Instant::now();
    for _ in 0..inner { drop(black_box(f(black_box(layout),black_box(groups)))); }
    start.elapsed().as_nanos()/inner as u128
}
mod opt8 {use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let mut used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    // Common passes need only the ordered result. Index by the same Arc allocation
    // once the pass grows large; the result keeps each indexed pointer alive.
    const LINEAR_LIMIT: usize = 8;
    loop {
        let Some(entry) = used.next() else {
            return shadows;
        };
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if seen.insert(Arc::as_ptr(&entry.copies), ()).is_none() {
            shadows.push(Arc::clone(&entry.copies));
        }
    }
    shadows
}
}
mod opt32 {use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let mut used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    // Common passes need only the ordered result. Index by the same Arc allocation
    // once the pass grows large; the result keeps each indexed pointer alive.
    const LINEAR_LIMIT: usize = 32;
    loop {
        let Some(entry) = used.next() else {
            return shadows;
        };
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if seen.insert(Arc::as_ptr(&entry.copies), ()).is_none() {
            shadows.push(Arc::clone(&entry.copies));
        }
    }
    shadows
}
}
mod opt64 {use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let mut used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    // Common passes need only the ordered result. Index by the same Arc allocation
    // once the pass grows large; the result keeps each indexed pointer alive.
    const LINEAR_LIMIT: usize = 64;
    loop {
        let Some(entry) = used.next() else {
            return shadows;
        };
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if seen.insert(Arc::as_ptr(&entry.copies), ()).is_none() {
            shadows.push(Arc::clone(&entry.copies));
        }
    }
    shadows
}
}
mod opt128 {use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let mut used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    // Common passes need only the ordered result. Index by the same Arc allocation
    // once the pass grows large; the result keeps each indexed pointer alive.
    const LINEAR_LIMIT: usize = 128;
    loop {
        let Some(entry) = used.next() else {
            return shadows;
        };
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if seen.insert(Arc::as_ptr(&entry.copies), ()).is_none() {
            shadows.push(Arc::clone(&entry.copies));
        }
    }
    shadows
}
}
mod opt192 {use super::*;
pub(super) fn pass_shadows<'a>(
    layout: &PassLayout,
    gathered: impl IntoIterator<Item = &'a InstanceShadows>,
) -> Vec<Arc<ShadowCopies>> {
    let attachments = attachment_shadows(layout, true, None, None);
    let mut used = (attachments.iter()).chain(gathered.into_iter().flat_map(|g| g.shadows.iter()));
    let mut shadows: Vec<Arc<ShadowCopies>> = Vec::new();
    // Common passes need only the ordered result. Index by the same Arc allocation
    // once the pass grows large; the result keeps each indexed pointer alive.
    const LINEAR_LIMIT: usize = 192;
    loop {
        let Some(entry) = used.next() else {
            return shadows;
        };
        if !shadows.iter().any(|had| Arc::ptr_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if seen.insert(Arc::as_ptr(&entry.copies), ()).is_none() {
            shadows.push(Arc::clone(&entry.copies));
        }
    }
    shadows
}
}
fn main() { let fs: &[(usize,Gather)] = &[(0, |a,b|old::pass_shadows(a,b)), (8,|a,b|opt8::pass_shadows(a,b)), (32,|a,b|opt32::pass_shadows(a,b)), (64,|a,b|opt64::pass_shadows(a,b)), (128,|a,b|opt128::pass_shadows(a,b)), (192,|a,b|opt192::pass_shadows(a,b))];for k in [1,8,16,32,64,128,192,256,384,512,1024,4096] {
 let (l,g,_pool)=input(&(0..k).collect::<Vec<_>>(),0,17);
 let mut vals=vec![Vec::new();fs.len()];
 for turn in 0..13 { for j in 0..fs.len() { let i=(turn+j)%fs.len();vals[i].push(timing(fs[i].1,&l,&g,(4096/k).max(1)));} }
 let med:Vec<_>=vals.iter_mut().map(|v|{v.sort_unstable();v[6]}).collect();
 println!("distinct={k} baseline_ns={} lim8={} lim32={} lim64={} lim128={} lim192={}",med[0],med[1],med[2],med[3],med[4],med[5]);
} }