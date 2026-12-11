import json,re,hashlib,runpy
from pathlib import Path
w=Path(__file__).resolve().parents[1]; o=w.parent;t=o/'v221-unified'
dt=runpy.run_path(str(t/'device/scripts/prepare-pong-wifi.py'))
n=dt['fdt_nodes']((o/'v221-intake/recovery-live.dtb').read_bytes()); c=dt['cells']
g=n['/soc/qcom,gdsc@17b004'];lease=n['/soc/syscon@162128'];rc=n['/soc/qcom,pcie@1c00000']
assert c(rc,'gdsc-vdd-supply')==c(g,'phandle')
assert c(g,'qcom,collapse-vote')==[c(lease,'phandle')[0],0] and c(lease,'reg')==[0x162128,4]
assert c(g,'qcom,gds-timeout')==[500] and 'qcom,no-status-check-on-disable' in g
assert c(g,'parent-supply')==c(rc,'vreg-cx-supply')
gd=(w/'stock/gdsc-regulator.c').read_bytes();ports=(w/'stock/gcc-waipio.c').read_bytes()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
assert blob(gd)=='7cf439b86da44aac33615b81cff588db10d0d9ea' and blob(ports)=='d02275962ca5f1ad682a5c61b7513288db134086'
for name,off,bit in [('slv_axi',0x7b020,0),('mstr_axi',0x7b028,1),('cfg_ahb',0x7b030,2),('slv_q2a_axi',0x7b01c,5)]:
 body=re.search(r'struct clk_branch gcc_pcie_0_'+name+r'_clk\s*=\s*\{(.*?)\n\};',ports.decode(),re.S)[1]
 assert f'0x{off:x}' in body and '.enable_reg = 0x62008,' in body and f'.enable_mask = BIT({bit})' in body
actual=next((o/'recovery-v221-history-20261124T075221Z.ao72MT').glob('v221-*/timeline.tsv')).read_text()
for s in ('gdsc=0x22f001 cfg-ahb=0x80000000 master-axi=0x80200220 slave-axi=0x80000220 pipe=0x80000000','firmware=stock-match file=REGDB_XIAOMI.BIN verified=3','Thor shared parent ARC votes acknowledged result=0 a=0x8 b=0x9'): assert s in actual
print('PASS stock live DT vote bit/domain/parent/timeout; pinned MiCode GDSC and four PCIe0 gate commands; physical v221 off-state and 3 WLAN firmware hashes confirmed')
