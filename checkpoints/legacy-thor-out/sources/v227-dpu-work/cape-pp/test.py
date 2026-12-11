from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
s=(p/'MiniIOMobileFramebuffer.cpp').read_text()
types=s[s.index('\tstruct Phase {'):s.index('\tstruct Sample {',s.index('\tstruct Phase {'))]
func=s[s.index('\tstatic void readPpDone'):s.index('\n\tbool readPhase',s.index('\tstatic void readPpDone'))]
src=s[s.index('struct ThorScanoutSnapshot {'):s.index('struct ThorScanoutRuntime {')]
runtime=s[s.index('static void\nthorObserveScanout'):s.index('/* Opt-in interaction diagnostics')]
assert 'ppSamples < 12' in runtime and runtime.index('sample = {};') < runtime.index('if (sample.ppSample)') and runtime.count('++ppSamples;')==1
assert 'thorDpuWrite' not in func+src+runtime and 'qualified=0' in runtime
t=(p/'test.in.cpp').read_text().replace('TYPES_METHOD',types+func).replace('OBSERVER_METHOD',src)
(p/'test.cpp').write_text(t)
subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.cpp'),'-o',str(p/'test')],check=True)
subprocess.run([str(p/'test')],check=True)
