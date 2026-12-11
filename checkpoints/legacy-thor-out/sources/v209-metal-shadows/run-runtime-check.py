"""Exercise the normal types and the exact release pass_shadows function in a test-only clone."""
from pathlib import Path
import hashlib,os,subprocess
root=Path(__file__).resolve().parent
host=root/'host-runtime-check'
host.mkdir(exist_ok=True)
clone=host/'translator'
if not clone.exists():
    subprocess.run(['cp','-cRp',root/'translator',clone],check=True)
rel=Path('crates/metal2vulkan-runtime/src')
release=root/'translator'/rel
tested=clone/rel
shadowtests=(release/'tests/shadow.rs').read_text()
a=shadowtests.index('fn shadow_in(');b=shadowtests.index('\n}',a)+2
factory=shadowtests[a:b].replace('shadow_key: ResourceKey::new(),','shadow_key: buffer,')
snippet=r'''
pub(crate) fn v209_check_real_types(){
    use crate::shadow::{Backing,ShadowBuffer,ShadowSource,ShadowTarget};
    use crate::shadow_merge::ScratchSpares;
    use std::sync::atomic::AtomicU64;
    use crate::tile_pass::TilePass;
    use std::collections::HashSet;
    FACTORY
    let layout=PassLayout{colors:vec![],depth_stencil:None,extent:[1,1],layers:1,samples:1,visibility:None,
        fetch_inputs:false,tile:TilePass{tile:Some([1,1]),sample_length:0,threadgroup_memory_length:0},sample_positions:vec![],fails_command_buffer:None};
    for count in [0,1,7,8,32,63,64,65,66,128,256,512,1024] {
        let same=ResourceKey::new();
        let pool:Vec<_>=(0..count).map(|_|shadow_in(ShadowBuffer::Fixed(vk::Buffer::null(),0),same,None,0..16)).collect();
        let seq:Vec<usize>=(0..count).rev().chain(0..count).chain((0..count*11).map(|i|(i*31)%count)).collect();
        let mut seen=HashSet::new();
        let order:Vec<_>=seq.iter().copied().filter(|i|seen.insert(*i)).collect();
        let groups:Vec<_>=seq.chunks(3).map(|chunk|{
            let shadows=chunk.iter().map(|&i|ShadowUse{copies:pool[i].clone(),writes:true,overwrites:false,kept:false,area:None,loads:None}).collect();
            InstanceShadows{shadows,..Default::default()}
        }).collect();
        let weak:Vec<_>=pool.iter().map(Arc::downgrade).collect();
        let before:Vec<_>=pool.iter().map(Arc::strong_count).collect();
        let got=pass_shadows(&layout,&groups);
        assert_eq!(got.len(),count);
        for (&i,item) in order.iter().zip(&got){
            assert!(Arc::ptr_eq(item,&pool[i]));
            assert_eq!(Arc::strong_count(item),before[i]+1);
        }
        drop((pool,groups));
        assert!(weak.iter().all(|w|w.strong_count()==1));
        drop(got);
        assert!(weak.iter().all(|w|w.upgrade().is_none()));
        println!("runtime_real_types unique={count} inputs={} first_use_identity=true equal_properties_distinct_objects=true ownership=true",seq.len());
    }
}
'''.replace('    FACTORY',factory)
for name,text in [
    ('render/shadows.rs',snippet),
    ('render.rs','pub(crate) use shadows::v209_check_real_types;'),
    ('lib.rs','/// Run the host-only validation wrapper in this test-only clone.\npub fn v209_test_real_types() { render::v209_check_real_types(); }')]:
    (tested/name).write_text((release/name).read_text()+'\n'+text+'\n')
driver=host/'runner'
driver.mkdir(exist_ok=True)
(host/'Cargo.toml').unlink(missing_ok=True)
(driver/'Cargo.toml').write_text('''[package]
name = "v209-real-types"
version = "0.0.0"
edition = "2024"
[workspace]
[dependencies]
metal2vulkan-runtime = {path="../translator/crates/metal2vulkan-runtime"}
[profile.dev]
debug=0
incremental=false
''')
(driver/'src').mkdir(exist_ok=True)
(driver/'src/main.rs').write_text('fn main(){metal2vulkan_runtime::v209_test_real_types();}\n')
tools=Path.home()/'.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin'
env={**os.environ,'PATH':str(tools)+':'+os.environ['PATH'],'RUSTC':str(tools/'rustc')}
subprocess.run([tools/'cargo','run','--offline','--jobs','2','--manifest-path',driver/'Cargo.toml','--target-dir',host/'target'],env=env,check=True)
