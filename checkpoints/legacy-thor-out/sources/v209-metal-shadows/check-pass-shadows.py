"""Compile both verbatim production functions against deterministic host shadow inputs."""
import hashlib
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
rel = Path('translator/crates/metal2vulkan-runtime/src/render/shadows.rs')
baseline = root.parent/'v194-gpu-cellular-candidate/runtime-build/rust-recovery'/rel

def function(source):
    whole = source.read_text()
    start = whole.index('pub(super) fn pass_shadows')
    return whole[start:whole.index('\n}', start) + 2]

def module(name, body):
    return 'mod ' + name + ' {\nuse super::*;\n' + body + '\n}\n'

old, new = function(baseline), function(root/rel)
source = (root/'fixture.rs').read_text()
for name, body in [('old',old),('new',new)]:
    source += module(name,body)
    # Separate probes. Timings, semantics and ownership tests use the verbatim bodies.
    with_counts = body.replace('Arc::ptr_eq(', 'linear_eq(')
    if name == 'new':
        mark='seen.insert(Arc::as_ptr(&entry.copies), ())'
        assert with_counts.count(mark) == 1
        with_counts=with_counts.replace(mark,'{ HASH_OPS.with(|n| n.set(n.get() + 1)); '+mark+' }')
        assert with_counts.count('    seen.extend(') == 1
        with_counts=with_counts.replace('    seen.extend(', '    HASH_OPS.with(|n| n.set(n.get() + shadows.len()));\n    seen.extend(')
    source += module(name+'_count',with_counts)
source += (root/'checks.rs').read_text()
(root/'exercised.rs').write_text(source)
compiler=Path.home()/'.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc'
subprocess.run([compiler,'-O','--edition=2024','-Dwarnings',root/'exercised.rs','-o',root/'check-pass-shadows'],check=True)
result=subprocess.run([root/'check-pass-shadows'],capture_output=True,text=True)
print(result.stdout,end='',flush=True)
if result.stderr:
    print(result.stderr)
result.check_returncode()
for name,body in [('baseline',old),('candidate',new)]:
    print(f'{name}_production_fn_sha256={hashlib.sha256(body.encode()).hexdigest()}')
