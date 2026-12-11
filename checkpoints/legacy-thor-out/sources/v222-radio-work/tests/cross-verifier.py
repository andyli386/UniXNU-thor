"""Export actual kernel reportChannel text from the tested transport states."""
from pathlib import Path
import subprocess,re,sys
p=Path(__file__).resolve().parents[1]
out=p/'build'
src=(out/'stage/drivers/PongPower/ThorMssVersionKernel.inc').read_text()
method=src[src.index('    void reportChannel() const {'):src.index('    ThorMssVersion::Session session{};')]
declaration='''#define IOLog printf
struct Published {
    const Ch::Session &channel;
    Ch::Result channelResult;
    bool channelRequested;
'''+method+'};\n#undef IOLog\n'
base=(p/'tests/qrtr.cpp').read_text()
base=base.replace('struct TestPort:',declaration+'\nstruct TestPort:')
ss=(p/'tests/fields-tests.inc').read_text()
point='t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);'
assert ss.count(point)==1
ss=ss.replace(point,point+'\n    printf("\\nSTART-QMI-%u\\n",v); Published{t.s,R::Closed,true}.reportChannel(); printf("END-QMI-%u\\n",v);')
base=base.replace('#include "fields-tests.inc"',ss)
f=out/'published-fixtures.cpp';f.write_text(base)
exe=out/'published-fixtures'
subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-O1','-g','-fsanitize=address,undefined',
               '-I'+str(out/'stage/drivers/PongPower'),'-iquote',str(p/'tests'),'-iquote',str(out),str(f),str(out/'smem.o'),'-o',str(exe)],check=True)
r=subprocess.check_output([exe],text=True)
for v in range(4):
    body=r.split(f'START-QMI-{v}\n')[1].split(f'END-QMI-{v}\n')[0]
    (out/f'published-fixture-{v}.txt').write_text(body)
    print(v,len(body.splitlines()),next(s for s in body.splitlines() if 'THOR QMI V222:' in s))
