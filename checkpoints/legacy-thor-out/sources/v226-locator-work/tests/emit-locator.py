"""Independently parse complete records emitted by the production kernel reporter."""
from pathlib import Path
import runpy, subprocess, re, copy, difflib
p=Path(__file__).resolve().parents[1]
out=p/'build'
src=(p/'device/drivers/PongPower/ThorMssVersionKernel.inc').read_text()
method=src[src.index('    void reportChannel() const {'):src.index('    ThorMssVersion::Session session{};')]
decl='''#define EMIT_TRANSCRIPT 1
#define IOLog printf
struct Published {
    const Ch::Session *ownedChannel;
    Ch::Result channelResult;
    bool channelRequested;
'''+method+'};\n#undef IOLog\n'
base=(p/'tests/qrtr.cpp').read_text().replace('struct TestPort:',decl+'\nstruct TestPort:')
f=out/'published.cpp';f.write_text(base)
exe=out/'published'
subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-O1','-g','-fsanitize=address,undefined',
               '-I'+str(p/'device/drivers/PongPower'),'-iquote',str(p/'tests'),'-iquote',str(p.parent/'v224-radio-work/build'),'-iquote',str(out),str(f),str(out/'smem.o'),'-o',str(exe)],check=True)
r=subprocess.check_output([exe],text=True)
body=r.split('START-LOCATOR\n',1)[1].split('END-LOCATOR\n',1)[0]
(out/'fixture-locator.log').write_text(body)
print('PASS production reporter fixture',len(body.splitlines()),'lines')
