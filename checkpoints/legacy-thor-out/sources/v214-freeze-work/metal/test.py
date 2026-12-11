from pathlib import Path
import subprocess,os,json,sys
p=Path(__file__).resolve().parent;out=p.parent.parent
base=out/'v206-metal-analysis/candidate';src=base/'NativeBridgeMetalFrontend.mm'
s=src.read_text();candidate=(p/src.name).read_text();fixture=(base/'test.mm').read_text()
def method(text):
 i=text.index('- (void)waitUntilCompleted {');return text[i:text.index('\n}',i)+2]
assert method(s) in fixture
gate=out/'v209-metal-shadows/translator/crates/metal2vulkan-runtime/src/command_buffer/gate.rs'
rust='''#![allow(dead_code)]
mod device {
 pub fn lock<T>(v:&std::sync::Mutex<T>)->std::sync::MutexGuard<'_,T>{v.lock().unwrap()}
}
mod error { pub struct TimedOut; pub struct Error; pub enum DeadlockCause {Exiting}
 impl From<DeadlockCause> for Error {fn from(_:DeadlockCause)->Self{Self}} }
mod exit_guard {
 pub const WAKE:std::time::Duration=std::time::Duration::from_millis(50);
 pub fn closed()->bool{false}
}
#[path="GATE"] mod gate;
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
}'''.replace('GATE',str(gate))
(p/'native-gate.rs').write_text(rust)
rustc=next(Path('/__THOR_ARCHIVE__/HOME/.rustup/toolchains').glob('1.98.1-*/bin/rustc'))
subprocess.run([rustc,'--edition=2021','--crate-type','staticlib','-O',p/'native-gate.rs','-o',p/'libnativegate.a'],check=True)
needle='static int nmb_command_buffer_wait(void *,uint64_t){\n ++waits; dispatch_semaphore_signal(entered);return mode.load();\n}'
mock='''extern "C" void *real_gate_new();
extern "C" int real_gate_wait(void *);
extern "C" void real_gate_end(void *);
extern "C" bool real_gate_awaited(void *);
extern "C" void real_gate_drop(void *);
static int nmb_command_buffer_wait(void *handle,uint64_t){
 ++waits;dispatch_semaphore_signal(entered);
 return handle?real_gate_wait(handle):mode.load();
}'''
assert needle in fixture;fixture=fixture.replace(needle,mock)
scenario='''if(!strncmp(scenario,"mixed-",6)){
  // The native transition holds its gate over the entire completion callback.
  // A has no destination, so finish calls its client inline. B dispatches the handler.
  const bool fixed=atoi(getenv("MIXED_FIXED"));
  const bool reverse=!strcmp(scenario,"mixed-dispatched-first");
  NBCommandBuffer *a=[NBCommandBuffer new];a.queue.completionQueue=nil;
  void *ga=real_gate_new(), *gb=real_gate_new();a->_handle=ga;b->_handle=gb;
  auto aEntered=dispatch_semaphore_create(0),bEntered=dispatch_semaphore_create(0);
  auto runA=dispatch_semaphore_create(0),runB=dispatch_semaphore_create(0);
  auto aRet=dispatch_semaphore_create(0),bRet=dispatch_semaphore_create(0);
  [a.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;
   dispatch_semaphore_signal(aEntered);dispatch_semaphore_wait(runA,DISPATCH_TIME_FOREVER);
   [b waitUntilCompleted];dispatch_semaphore_signal(aRet);
  } copy]];
  [b.completedHandlers addObject:[^(id<MTLCommandBuffer> u){(void)u;
   dispatch_semaphore_signal(bEntered);dispatch_semaphore_wait(runB,DISPATCH_TIME_FOREVER);
   [a waitUntilCompleted];dispatch_semaphore_signal(bRet);
  } copy]];
  auto nativeA=dispatch_group_create();
  dispatch_group_async(nativeA,global,^{[a finish];real_gate_end(ga);});
  [b finish];real_gate_end(gb);
  assert(signalWithin(aEntered,2000)&&signalWithin(bEntered,2000));
  dispatch_semaphore_signal(reverse?runB:runA);
  assert(signalWithin(entered,1500));  // first waiter definitely reached the real native gate
  dispatch_semaphore_signal(reverse?runA:runB);
  if(fixed){
   assert(signalWithin(aRet,2000)&&signalWithin(bRet,2000));
   assert(finished(a.handlers,1000)&&finished(b.handlers,1000)&&finished(nativeA,1000));
   assert(a->_resourceHandoffFinished&&b->_resourceHandoffFinished);
   real_gate_drop(ga);real_gate_drop(gb);
  }else{
   assert(!signalWithin(aRet,250)&&!signalWithin(bRet,250));
   assert(!finished(a.handlers,0)&&!finished(b.handlers,0)&&real_gate_awaited(ga));
   assert(!finished(nativeA,0)); // its callback cannot open the gate until it returns
  }
 }else if(!strcmp(scenario,"rust-refusal")){'''
assert 'if(!strcmp(scenario,"rust-refusal")){' in fixture;fixture=fixture.replace('if(!strcmp(scenario,"rust-refusal")){',scenario)
for variant,source in [('baseline',s),('candidate',candidate)]:
 code=fixture.replace(method(s),method(source));f=p/(variant+'.mm');f.write_text(code);binary=f.with_suffix('-test') if False else p/(variant+'-test')
 subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fobjc-arc','-fblocks','-framework','Foundation','-framework','Metal','-fsanitize=address,undefined',f,p/'libnativegate.a','-o',binary],check=True)
 env={**os.environ,'GRAPH_FIXED':'1','MIXED_FIXED':str(int(variant=='candidate')),'ASAN_OPTIONS':'detect_leaks=0'}
 cases=['mixed-inline-first','mixed-dispatched-first','rust-refusal','own','nested','public','local-failure','queue-serial','queue-concurrent','queue-distinct','queue-child','queue-empty','queue-replaced','queue-local','queue-ordinary','ring2','ring3','ring6','ring3-nested','ring3-broken']
 for case in cases:
  print(variant,case,flush=True)
  subprocess.run([binary,'1',case],env=env,check=True,timeout=12)
 print(variant,'PASS',len(cases),flush=True)
