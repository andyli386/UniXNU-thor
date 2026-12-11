#![allow(dead_code)]
mod device {
 pub fn lock<T>(v:&std::sync::Mutex<T>)->std::sync::MutexGuard<'_,T>{v.lock().unwrap()}
}
mod error { pub struct TimedOut; pub struct Error; pub enum DeadlockCause {Exiting}
 impl From<DeadlockCause> for Error {fn from(_:DeadlockCause)->Self{Self}} }
mod exit_guard {
 pub const WAKE:std::time::Duration=std::time::Duration::from_millis(50);
 pub fn closed()->bool{false}
}
#[path="/__THOR_ARCHIVE__/THOR_OUT/v209-metal-shadows/translator/crates/metal2vulkan-runtime/src/command_buffer/gate.rs"] mod gate;
use std::sync::Arc;
struct FixtureGate { gate:Arc<gate::Gate>, held:std::sync::Mutex<Option<gate::Hold<()>>> }
#[no_mangle] pub extern "C" fn real_gate_new()->*mut std::ffi::c_void {
 let g=Arc::new(gate::Gate::default());let held=gate::Hold::new(&Arc::new(()),&g);
 Box::into_raw(Box::new(FixtureGate{gate:g,held:std::sync::Mutex::new(Some(held))})).cast()
}
#[no_mangle] pub extern "C" fn real_gate_wait(token:*mut std::ffi::c_void)->i32{
 let v=unsafe {&*token.cast::<FixtureGate>()};v.gate.wait().unwrap();0
}
#[no_mangle] pub extern "C" fn real_gate_end(token:*mut std::ffi::c_void) {
 let v=unsafe {&*token.cast::<FixtureGate>()};v.gate.finish();drop(v.held.lock().unwrap().take());
}
#[no_mangle] pub extern "C" fn real_gate_awaited(token:*mut std::ffi::c_void)->bool{
 (unsafe {&*token.cast::<FixtureGate>()}).gate.awaited()
}
#[no_mangle] pub extern "C" fn real_gate_drop(token:*mut std::ffi::c_void) {
 drop(unsafe{Box::from_raw(token.cast::<FixtureGate>())});
}