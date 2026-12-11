from pathlib import Path
import difflib
import hashlib
import subprocess
import tempfile

here = Path(__file__).resolve().parent
parent = here.parent
relative = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
live = (parent / 'v203-display-120hz/build-tree/.cache/xnu-work' / relative).read_text()
assert hashlib.sha256(live.encode()).hexdigest() == '264e2f3cbecf0c5c2d6b786606b0a5105b46ef7f9433e90ee90346f81dce426e'
fixed = live
for old, new in (
    ('const bool sparseCpuReceipt = !fThorRetainedCadence && !budgetedReceipt',
     'const bool sparseCpuReceipt = !budgetedReceipt'),
    ('if (!fThorRetainedCadence && nativeCpuSample && cadenceReceipt)',
     'if (nativeCpuSample && cadenceReceipt)'),
):
    assert fixed.count(old) == 1
    fixed = fixed.replace(old, new)
patch = ''.join(difflib.unified_diff(live.splitlines(True), fixed.splitlines(True), 'a/' + relative, 'b/' + relative))
(here / 'unshipped-allow-cpu-frame-samples.patch').write_text(patch)
original_test = (parent / 'v202-present-observer/regression.py').read_text()
oldcheck = 'm=b;m.cadence=true; at(m,good,time+10000000,false);'
assert original_test.count(oldcheck) == 1
for tag,source,expected in [('v203-C',live,'false'),('isolated-candidate',fixed,'true')]:
    extra = """
 m=b;m.cadence=true;u64 cLast=100000;unsigned cReceipts=0;
 for(unsigned i=0;i<36000;i++) {
  u64 t=100000+u64(i)*1000000/120;
  auto s=candidate(m,good,i,t,t,n,z,&cLast);
  if(s.fingerprint){ck(s.receipt);++cReceipts;}
 }
 ck(cReceipts==COUNT);
 m.cpu=false;at(m,good,time+12000000,false);
 m.cpu=true;m.gpu=true;at(m,good,time+12000000,false);
 m.gpu=false;m.desktop=false;at(m,good,time+12000000,false);
 std::printf("C native pixels after ordinary budget: %u fingerprints in 36000 frames\\n",cReceipts);
""".replace('COUNT','299' if expected=='true' else '0')
    test = original_test.replace(oldcheck, oldcheck.replace('false);',expected+');')+extra)
    # The original generator resolves nearby versions by path; preserve each
    # version's control while placing generated code and binaries in scratch.
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        test=test.replace("out.parent/'v201-desktop-freeze",repr(str(parent))+" / 'v201-desktop-freeze")
        test=test.replace("("+repr(str(parent))+" /", "(Path("+repr(str(parent))+") /")
        (out/'MiniIOMobileFramebuffer.cpp').write_text(source)
        (out/'replay.py').write_text(test)
        result=subprocess.run(['/usr/bin/python3', str(out/'replay.py')],text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stdout+result.stderr)
        print(tag,result.stdout,sep='\n')
