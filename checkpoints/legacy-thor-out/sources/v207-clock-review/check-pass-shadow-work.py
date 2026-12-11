"""Run the linked source's identity-gathering loop with a counting probe instead of wall-clock timings."""
import pathlib, subprocess, tempfile
base=pathlib.Path(__file__).resolve().parents[1]
src=(base/'v194-gpu-cellular-candidate/runtime-build/rust-recovery/translator/crates/metal2vulkan-runtime/src/render/shadows.rs').read_text()
a=src.index('pub(super) fn pass_shadows');b=src.index('\n}',a)+2
fn=src[a:b].replace('pub(super) fn','fn').replace('Arc::ptr_eq(had, &used.copies)','{ comparisons.set(comparisons.get()+1); Arc::ptr_eq(had, &used.copies) }')
fn=fn.replace('layout: &PassLayout,','comparisons: &std::cell::Cell<usize>, layout: &PassLayout,')
prefix="""use std::sync::Arc;
struct ShadowCopies(u32);
struct PassLayout;
struct ShadowUse {copies:Arc<ShadowCopies>}
struct InstanceShadows {shadows:Vec<ShadowUse>}
fn attachment_shadows(_: &PassLayout,_:bool,_:Option<()>,_:Option<()>)->Vec<ShadowUse>{Vec::new()}
"""
main="""
fn main() {
 for count in [8usize, 16, 32, 64, 128, 256] {
    for diverse in [true,false] {
        let common=Arc::new(ShadowCopies(0));
        let groups:Vec<_>=(0..count).map(|i|InstanceShadows{shadows:vec![ShadowUse{copies:if diverse{Arc::new(ShadowCopies(i as u32))}else{common.clone()}}]}).collect();
        let comparisons=std::cell::Cell::new(0);let gathered=pass_shadows(&comparisons,&PassLayout,&groups);
        let distinct=if diverse{count}else{1};let expected=if diverse{count*(count-1)/2}else{count-1};
        assert_eq!((gathered.len(),comparisons.get()),(distinct,expected));
        assert_eq!(gathered.iter().map(|c|c.0).collect::<Vec<_>>(),(0..distinct as u32).collect::<Vec<_>>());
        println!("groups={count} unique={distinct} pointer_comparisons={expected}");
    }
 }
}"""
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp);(p/'audit.rs').write_text(prefix+fn+main);rust=pathlib.Path.home()/'.rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
 subprocess.run([rust,'--edition','2021','-O',p/'audit.rs','-o',p/'audit'],check=True)
 subprocess.run([p/'audit'],check=True)
