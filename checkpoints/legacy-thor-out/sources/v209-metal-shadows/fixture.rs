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
