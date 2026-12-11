from pathlib import Path
import subprocess
root=Path(__file__).resolve().parent
src=(root/'exercised.rs').read_text()
i=src.index('fn input('); j=src.index('fn allocations',i); k=src.index('fn timing'); q=src.index('fn bench(')
h=src[:i]+src[i:j]+src[k:q]
for limit in [8,32,64,128,192]:
 lo=src.index('mod new {'); hi=src.index('mod new_count',lo)
 h+=src[lo:hi].replace('mod new {',f'mod opt{limit} {{').replace('LINEAR_LIMIT: usize = 8;',f'LINEAR_LIMIT: usize = {limit};')
h+='fn main() { let fs: &[(usize,Gather)] = &[(0, |a,b|old::pass_shadows(a,b)), '+', '.join(f'({n},|a,b|opt{n}::pass_shadows(a,b))' for n in [8,32,64,128,192])+'];'
h+='''for k in [1,8,16,32,64,128,192,256,384,512,1024,4096] {
 let (l,g,_pool)=input(&(0..k).collect::<Vec<_>>(),0,17);
 let mut vals=vec![Vec::new();fs.len()];
 for turn in 0..13 { for j in 0..fs.len() { let i=(turn+j)%fs.len();vals[i].push(timing(fs[i].1,&l,&g,(4096/k).max(1)));} }
 let med:Vec<_>=vals.iter_mut().map(|v|{v.sort_unstable();v[6]}).collect();
 println!("distinct={k} baseline_ns={} lim8={} lim32={} lim64={} lim128={} lim192={}",med[0],med[1],med[2],med[3],med[4],med[5]);
} }'''
(root/'thresholds.rs').write_text(h)
c=Path.home()/'.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc'
subprocess.run([c,'-O','-Awarnings','--edition=2024',root/'thresholds.rs','-o',root/'thresholds'],check=True)
subprocess.run([root/'thresholds'],check=True)
