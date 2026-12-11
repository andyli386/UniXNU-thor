from pathlib import Path
import subprocess,os
p=Path(__file__).resolve().parent
prefix=Path('translator/crates/metal2vulkan-runtime/src')
for root,mode in [(p.parent/'v221-cadence-work','old'),(p,'new')]:
    methods=[]
    for name,meth in [('texture.rs','new_texture'),('buffer.rs','new_buffer'),('buffer_descriptor.rs','new_buffer_with_bytes'),('buffer_descriptor.rs','new_buffer_with_descriptor')]:
        s=(root/prefix/name).read_text()
        start=s.index('    pub fn '+meth+'(');end=s.index('\n    }\n',start)+6
        methods.append(s[start:end])
    target=p/('replay-'+mode);src=target.with_suffix('.rs')
    src.write_text((p/'creation-order.rs.in').read_text().replace(' METHODS','\n'.join(methods)))
    subprocess.run(['/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc','--edition=2024','-A','warnings','-C','opt-level=1',str(src),'-o',str(target)],check=True)
    subprocess.run([target,mode],check=True)
