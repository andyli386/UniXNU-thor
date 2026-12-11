from pathlib import Path
import hashlib,json,runpy,subprocess
out=Path(__file__).resolve().parents[2]
def read(p):return (out/p).read_bytes()
f=runpy.run_path(str(out/'v225-unified/device/scripts/prepare-pong-wifi.py'))
dt=read('v221-intake/recovery-live.dtb')
nodes=f['fdt_nodes'](dt);cells=f['cells']
ph={cells(v,'phandle')[0]:v for v in nodes.values() if 'phandle' in v}
pc=nodes['/soc/qcom,pcie@1c00000']
cn=nodes['/soc/qcom,cnss-qca6490@b0000000']
rails={}
for k in ('vreg-1p8','vreg-0p9'):
    reg=ph[cells(pc,k+'-supply')[0]]['regulator-name'].strip(b'\0').decode()
    rails[k]=[reg,cells(pc,'qcom,'+k+'-voltage-level')]
assert rails=={'vreg-1p8':['pm8350c_l10',[1200000,1200000,18000]],'vreg-0p9':['pm8350_l5',[880000,880000,75200]]}
training_freqs=cells(pc,'max-clock-frequency-hz')
assert cells(pc,'qcom,bw-scale')==[64,64,19200000,64,64,19200000,256,256,100000000]
assert cells(pc,'qcom,phy-status-offset')==[0x214] and cells(pc,'qcom,phy-status-bit')==[6]
assert pc['reset-names']==b'pcie_0_core_reset\0pcie_0_phy_reset\0'
seq=[list(x) for x in zip(*[iter(cells(pc,'qcom,phy-sequence'))]*3)]
boards={}
for name,path in [('pong','v225-unified/device/configs/pong-wifi-sm8475.json'),('zizhan','v209-present/zizhan-latest/configs/zizhan-wifi-sm8475.json')]:
    ref=json.loads(read(path))
    assert len(ref['pcie']['phy_sequence'])==len(seq)==82
    diffs=[i for i,(a,b) in enumerate(zip(seq,ref['pcie']['phy_sequence'])) if a!=b]
    extra=[]
    for rail in ref['rails']:
        if rail['supply']+'-supply' not in cn:extra.append(rail['resource'])
        else:assert cells(cn,'qcom,'+rail['supply']+'-config')==rail['request']
    boards[name]={'phy_differences':diffs,'extra_rails':extra}
assert boards['pong']=={'phy_differences':[],'extra_rails':['smpe3']}
assert len(boards['zizhan']['phy_differences'])==6 and not boards['zizhan']['extra_rails']
stock=out/'v222-wifi-work/stock'
for name,sha in [('gcc-waipio.c','d02275962ca5f1ad682a5c61b7513288db134086'),('pci-msm.c','4f6a461540ed9828e1bccdfa579998208b480afb')]:
    assert subprocess.check_output(['git','hash-object',str(stock/name)],text=True).strip()==sha
gcc=(stock/'gcc-waipio.c').read_text()
for s in ['F(100000000, P_GCC_GPLL0_OUT_MAIN, 6, 0, 0)','{ P_GCC_GPLL0_OUT_MAIN, 1 }','.cmd_rcgr = 0x7b048,','.freq_tbl = ftbl_gcc_pcie_0_phy_rchng_clk_src','[VDD_LOW] = 100000000','reg = 0x62018,','halt_reg = 0x7b044,']:
    assert s in gcc,s
msm=(stock/'pci-msm.c').read_text()
enable=msm[msm.index('static int msm_pcie_enable(struct msm_pcie_dev_t *dev)\n{'):]
import re
npipe=int(re.search(r'#define MSM_PCIE_MAX_PIPE_CLK \((\d+)\)',msm)[1])
clocks=msm.split('msm_pcie_clk_info[MAX_RC_NUM][MSM_PCIE_MAX_CLK] = {',1)[1].split('\n\t},',1)[0]
ref_index=re.findall(r'\{NULL, "([^"]+)"',clocks).index('pcie_phy_refgen_clk')
assert npipe==1 and ref_index==9 and training_freqs[npipe+ref_index]==100000000
pos=[enable.index(s) for s in ['gpio_set_value(dev->gpio[MSM_PCIE_GPIO_PERST]','msm_pcie_vreg_init(dev)','msm_pcie_clk_init(dev)','PCIE20_PARF_DEVICE_TYPE','pcie_phy_init(dev)']]
assert pos==sorted(pos) and 'clkfreq[i + MSM_PCIE_MAX_PIPE_CLK]' in msm
print(json.dumps(dict(dt_sha256=hashlib.sha256(dt).hexdigest(),rc_rails=rails,refgen_hz=100000000,rate_cfg_source=1,hid_divider=11,boards=boards),indent=2))
