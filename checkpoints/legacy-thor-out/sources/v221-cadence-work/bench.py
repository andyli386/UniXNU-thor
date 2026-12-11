from pathlib import Path
import re,subprocess,time
w=Path(__file__).resolve().parent;b=w.parent/'v209-metal-shadows'
rust='/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc'
r=Path('translator/crates/metal2vulkan-runtime/src')
src=(b/r/'memory.rs').read_text()
a=src.index('#[derive(Debug)]\npub(super) struct Pool<T>');e=src.rindex('    /// Its live blocks, by kind, into `census`')
native=src[a:e]+'}\n'
header='''mod real_pool {
use std::time::{Instant,Duration};
use super::range::RangeAllocator;
const KEPT_EMPTY_BLOCKS: usize = 2;
const KEPT_EMPTY_FOR: Duration = Duration::from_secs(1);
'''+native+'}\n'
for mode,root in [('baseline',b),('candidate',w)]:
 h=(w/(mode+'.rs')).read_text().split('fn p(n:u64,')[0]
 h=h.replace('struct Memory{','struct Memory{\n native:[real_pool::Pool<()>;2],')
 h=h.replace('self.growth.fetch_add(1,SeqCst);self.next[p.1 as usize]', 'self.native[p.1 as usize].pooled_bytes().max(4*MIB).min(BLOCK)')
 a=h.index('  if self.fail_hit');e=h.index('\n }',a)
 h=h[:a]+'''  let placed=self.native[p.1 as usize].place(n,4);
  Ok(placed.map(|_|Placement{index:p.1,size:n}))'''+h[e:]
 src=h.replace('const MIB:', '#[path="'+str(root/r/'range.rs')+'"]mod range;\n'+header+'const MIB:')
 src+='''
fn main(){
 use std::hint::black_box;
 for blocks in [1,4,16,64,256]{
  let m=Mutex::new(Memory::new());let d=ash::Device::default();
  for _ in 0..blocks {lock(&m).native[0].add(BLOCK,false,(),0);}
  let now=std::time::Instant::now();
  for _ in 0..100_000{black_box(prod::ask(&m,&d,1,black_box(4),Fit::Pooled,Holds::Buffers)).unwrap();}
  let ns=now.elapsed().as_nanos() as f64/100000.0;
  assert!(lock(&d.makes).is_empty());println!("{blocks} {ns:.2}");
 }
}
'''
 f=w/(mode+'-bench.rs');f.write_text(src)
 subprocess.run([rust,'--edition=2024','-O',str(f),'-o',str(w/(mode+'-bench'))],check=True)
report={m:{n:[] for n in [1,4,16,64,256]} for m in ['baseline','candidate']}
for iteration in range(8):
 for mode in (['baseline','candidate'] if iteration%2==0 else ['candidate','baseline']):
  for row in subprocess.check_output([str(w/(mode+'-bench'))],text=True).splitlines():
   n,val=row.split();report[mode][int(n)].append(float(val))
import statistics,json
report['median']={m:{n:statistics.median(rows) for n,rows in report[m].items()} for m in ['baseline','candidate']}
(w/'bench.json').write_text(json.dumps(report,indent=2)+'\n')
print(report['median'])
