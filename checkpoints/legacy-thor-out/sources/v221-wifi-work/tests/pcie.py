import re,subprocess,hashlib,difflib
from pathlib import Path
w=Path(__file__).resolve().parents[1];out=w.parent;b=w/'build';rel=Path('device/drivers/NativeUfs/ModemFirmwareAccess.h')
before=(b/'ModemFirmwareAccess.before-0002.h').read_text()
after=(w/rel).read_text()
code=after[after.index('static void thorWifiObservePcieClocks'):after.index('// Use the existing verified, read-only GPT lease')]
(b/'pcie.inc').write_text(code)
exe=b/'pcie-test'
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fsanitize=address,undefined','-I'+str(b),str(w/'tests/pcie.cpp'),'-o',str(exe)],check=True)
for mode in ['valid','no-memory','no-map','wrong-length','null-address']:
    output=subprocess.check_output([str(exe),mode],text=True).strip();print(mode,output,flush=True)
    assert ('gdsc=0x80000000 cfg-ahb=0x21 master-axi=0x32 slave-axi=0x43 pipe=0x54' if mode=='valid' else 'gcc-map-unavailable') in output
fdt=out/'v221-intake/recovery-live.dtb'
get=lambda node,key:subprocess.check_output(['fdtget','-tu',str(fdt),node,key],text=True).split()
base,size=map(int,get('/soc/clock-controller@100000','reg'))
assert base==0x100000 and 0x7b000+4096<=size
print('Live Thor DT confirms GCC range',hex(base),hex(size), 'PCIe0 only; no access to RC PARF, DBI, or endpoint BAR.')
assert 'kIOMapReadOnly' in code
assert code.count('registers[')==5 and len(re.findall(r'registers\[0x(?:04|20|28|30|3c) / 4\];',code))==5
p=w/'0002-observe-wlan-pcie0-gcc-clocks.patch'
p.write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),'a/'+str(rel),'b/'+str(rel))))
print('patch',hashlib.sha256(p.read_bytes()).hexdigest())
print('object',hashlib.sha256((b/'PongUfsTransport-candidate.o').read_bytes()).hexdigest())
