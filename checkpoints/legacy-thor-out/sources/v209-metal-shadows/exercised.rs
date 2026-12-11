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
mod new {
use super::*;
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
mod new_count {
use super::*;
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
        if !shadows.iter().any(|had| linear_eq(had, &entry.copies)) {
            shadows.push(Arc::clone(&entry.copies));
            if shadows.len() > LINEAR_LIMIT {
                break;
            }
        }
    }
    let mut seen: KeyMap<*const ShadowCopies, ()> =
        KeyMap::with_capacity_and_hasher(2 * LINEAR_LIMIT, Default::default());
    HASH_OPS.with(|n| n.set(n.get() + shadows.len()));
    seen.extend(shadows.iter().map(|copies| (Arc::as_ptr(copies), ())));
    for entry in used {
        if { HASH_OPS.with(|n| n.set(n.get() + 1)); seen.insert(Arc::as_ptr(&entry.copies), ()) }.is_none() {
            shadows.push(Arc::clone(&entry.copies));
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
fn allocations<T>(f:impl FnOnce()->T)->(T,usize) {
    ALLOCS.with(|c|c.set(0)); TRACK_ALLOCS.with(|c|c.set(true));
    let value=f();
    TRACK_ALLOCS.with(|c|c.set(false)); (value,ALLOCS.with(Cell::get))
}
fn semantics(f:Gather,ids:&[usize],top:usize,group:usize) -> usize {
    let (layout,groups,pool)=input(ids,top,group);
    let mut seen=HashSet::new();
    let order:Vec<_>=ids.iter().copied().filter(|i|seen.insert(*i)).collect();
    let weak:Vec<Weak<_>>=pool.iter().map(Arc::downgrade).collect();
    let before:Vec<_>=pool.iter().map(Arc::strong_count).collect();
    let (result,nalloc)=allocations(||f(&layout,&groups));
    assert_eq!(result.len(),order.len());
    for (&i,actual) in order.iter().zip(&result) {
        assert!(Arc::ptr_eq(&pool[i],actual));
        assert_eq!(actual.0,7);
    }
    for (i,item) in pool.iter().enumerate() {
        assert_eq!(Arc::strong_count(item),before[i]+usize::from(seen.contains(&i)));
    }
    drop((layout,groups,pool));
    assert!(weak.iter().enumerate().all(|(i,w)| w.strong_count()==usize::from(seen.contains(&i))));
    drop(result);
    assert!(weak.iter().all(|w| w.upgrade().is_none()));
    nalloc
}
fn counts(f:Gather,layout:&PassLayout,groups:&[InstanceShadows])->(usize,usize) {
    LINEAR_OPS.with(|n|n.set(0)); HASH_OPS.with(|n|n.set(0));
    black_box(f(layout,groups));
    (LINEAR_OPS.with(Cell::get),HASH_OPS.with(Cell::get))
}
fn timing(f:Gather,layout:&PassLayout,groups:&[InstanceShadows],inner:usize)->u128 {
    let start=Instant::now();
    for _ in 0..inner { drop(black_box(f(black_box(layout),black_box(groups)))); }
    start.elapsed().as_nanos()/inner as u128
}
fn bench(label:&str,ids:&[usize],top:usize,inner:usize,old:Gather,new:Gather) {
    let (layout,groups,_pool)=input(ids,top,17);
    let old_count=counts(|a,b|old_count::pass_shadows(a,b),&layout,&groups);
    let new_count=counts(|a,b|new_count::pass_shadows(a,b),&layout,&groups);
    let unique=ids.iter().collect::<HashSet<_>>().len();
    if unique<=64 {assert_eq!(old_count,new_count);assert_eq!(new_count.1,0);}
    if unique==ids.len() && unique>64 {assert_eq!(old_count,(unique*(unique-1)/2,0));assert_eq!(new_count,(2080,unique));}
    if unique<ids.len() && unique>64 {
        let promoted=ids.iter().scan(HashSet::new(),|seen,i|{seen.insert(i);Some(seen.len())}).position(|n|n==65).unwrap();
        assert!(new_count.0<=64*(promoted+1)); assert_eq!(new_count.1,64+ids.len()-promoted);
    }
    black_box(old(&layout,&groups));black_box(new(&layout,&groups));
    let (mut a,mut b)=(Vec::new(),Vec::new());
    for k in 0..11 {
        if k%2==0 {a.push(timing(old,&layout,&groups,inner)); b.push(timing(new,&layout,&groups,inner));}
        else {b.push(timing(new,&layout,&groups,inner));a.push(timing(old,&layout,&groups,inner));}
    }
    a.sort_unstable(); b.sort_unstable();
    println!("bench {label} n={} unique={unique} old_linear={} new_linear={} new_hash_insert_requests={} median_old_ns={} median_new_ns={}",ids.len(),old_count.0,new_count.0,new_count.1,a[5],b[5]);
}
fn main(){
    let old:Gather=|a,b|old::pass_shadows(a,b);
    let new:Gather=|a,b|new::pass_shadows(a,b);
    let cases:Vec<(&str,Vec<usize>,usize,usize)>=vec![
        ("empty",vec![],0,1),("one",vec![0],0,1),
        ("same-all",vec![0;1024],8,11),("only-attachments",vec![4,1,4,3,1,2],6,2),
        ("one-group",vec![5,1,2,5,2,1,8,9,11,16,18,8],0,64),
        ("first-seen-across-groups",vec![5,2,5,6,1,3,2,6,7,4,5,9,8,0,6,8,3],4,3),
        ("all-equal-values-distinct-objects",(0..4096).rev().collect(),3,19),
        ("mixed-after-promotion",(0..2111).map(|i|if i%7==0{i/7}else{i%13}).collect(),7,24),
        ("sixty-four-for-long-prefix-then-65",(0..3500).map(|i|if i>=3400{i%65}else{i%64}).collect(),5,10)];
    let mut n=0;
    for (label,ids,top,group) in cases {
        let a=semantics(old,&ids,top,group);let b=semantics(new,&ids,top,group);
        if ids.iter().collect::<HashSet<_>>().len()<=64 {assert_eq!(a,b);}
        println!("semantic {label} n={} checked_order_identity_lifetime=true old_allocs={a} new_allocs={b}",ids.len());n+=1;
    }
    for u in 0..=72{
        let ids:Vec<_>=(0..u).chain((0..u).rev()).cycle().take(u*17).collect();
        let a=semantics(old,&ids,0,4);let b=semantics(new,&ids,0,4);
        if u<=64{assert_eq!(a,b);}else{assert!(b>a);}
        n+=1;
    }
    for seed in 1..=128u32{
        let mut state=seed;let distinct=(seed%97+1) as usize;
        let ids:Vec<_>=(0..1024).map(|_|{state=state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);(state>>8) as usize%distinct}).collect();
        semantics(new,&ids,seed as usize%18,seed as usize%37+1);n+=1;
    }
    // Lost first-use order, accidental content equality and a dangling identity must each fail.
    let bad:Vec<(&str,Gather)>=vec![("reordered",|a,b| {let mut out=new::pass_shadows(a,b);out.reverse();out}),
        ("equal-value-objects-collapsed",|a,b|{let mut out=new::pass_shadows(a,b);out.dedup_by(|a,b|a.0==b.0);out}),
        ("missing-retained-object",|a,b|{let mut out=new::pass_shadows(a,b);out.pop();out})];
    let hook=std::panic::take_hook();std::panic::set_hook(Box::new(|_|{}));
    for (label,f) in bad{assert!(std::panic::catch_unwind(||semantics(f,&[3,1,8,3],1,2)).is_err());println!("negative {label} rejected=true");}
    std::panic::set_hook(hook);
    println!("semantic_cases={n}");
    for k in [1,8,9,32,64,65,128,256,512,1024,2048,4096,8192]{
        let seq:Vec<_>=(0..k).collect();bench("all-distinct",&seq,0,(4096/k).max(1),old,new);
    }
    bench("single-identity",&vec![0;8192],0,7,old,new);
    bench("eight-identities",&(0..8192).map(|i|i%8).collect::<Vec<_>>(),0,7,old,new);
    bench("64-identities",&(0..8192).map(|i|i%64).collect::<Vec<_>>(),0,7,old,new);
    bench("mixed-1024-identities",&(0..8192).map(|i|(i*17)%1024).collect::<Vec<_>>(),4,2,old,new);
}
