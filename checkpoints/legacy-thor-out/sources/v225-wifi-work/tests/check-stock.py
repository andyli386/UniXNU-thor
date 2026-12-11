from pathlib import Path
import subprocess,re,json
p=Path(__file__).resolve().parent.parent;o=p.parent
fdt=o/'v203c-freeze-intake-20261123-131749.T62hzg/recovery-live.fdt'
def field(node,name,t='s'):
    return subprocess.check_output(['fdtget','-t',t,fdt,node,name],text=True).strip()
rc='/soc/qcom,pcie@1c00000'
names=field(rc,'clock-names').split()
rates=list(map(int,field(rc,'max-clock-frequency-hz','u').split()))
assert rates[names.index('pcie_0_aux_clk')]==19200000
assert field(rc,'qcom,vreg-cx-voltage-level','x').split()[1]=='100'
assert field(rc,'qcom,vreg-mx-voltage-level','x').split()[1]=='100'
assert field('/soc/rsc@17a00000/rpmh-regulator-mxlvl','qcom,resource-name')=='mx.lvl'
assert field('/soc/rsc@17a00000/rpmh-regulator-mxlvl/regulator-pm8450-s6-level','phandle','x')==field(rc,'vreg-mx-supply','x')
f=o/'v222-wifi-work/stock/gcc-waipio.c'
assert subprocess.check_output(['git','hash-object',f],text=True).strip()=='d02275962ca5f1ad682a5c61b7513288db134086'
src=f.read_text()
for n,terms in [('static struct clk_rcg2 gcc_pcie_0_aux_clk_src =',['.cmd_rcgr = 0x7b064', '.hid_width = 5','ftbl_gcc_pcie_0_aux_clk_src','gcc_waipio_regulators']),
                ('static struct clk_branch gcc_pcie_0_aux_clk =',['.halt_reg = 0x7b034','BRANCH_HALT_VOTED','.enable_reg = 0x62008','.enable_mask = BIT(3)']),
                ('static const struct freq_tbl ftbl_gcc_pcie_0_aux_clk_src[]',['F(19200000, P_BI_TCXO, 1, 0, 0)']),
                ('static const struct parent_map gcc_parent_map_2[]',['P_BI_TCXO, 0']),
                ('static struct clk_vdd_class *gcc_waipio_regulators[]',['&vdd_cx','&vdd_mxa'])]:
    part=src.split(n,1)[1].split('\n};',1)[0]
    assert all(t in part for t in terms)
print('PASS real Thor DT 19.2MHz PCIe0 AUX, RC0 CX/MXA shared supplies level 256, pinned MiCode stock RCG2/branch/TCXO parent map and local voting bit')
pci=o/'v222-wifi-work/stock/pci-msm.c'
assert subprocess.check_output(['git','hash-object',pci],text=True).strip()=='4f6a461540ed9828e1bccdfa579998208b480afb'
pci_src=pci.read_text()
assert 'clk_set_parent(dev->pipe_clk_mux, dev->pipe_clk_ext_src)' in pci_src
assert 'clk_set_parent(dev->pipe_clk_mux, dev->ref_clk_src)' in pci_src
assert all(n in names for n in ['pcie_pipe_clk_mux','pcie_pipe_clk_ext_src','pcie_0_ref_clk_src'])
for n,terms in [('clk_regmap_mux gcc_pcie_0_pipe_clk_src =',['.reg = 0x7b060','.width = 2','gcc_parent_map_4']),
                ('parent_map gcc_parent_map_4[]',['P_PCIE_0_PIPE_CLK, 0','P_BI_TCXO, 2']),
                ('clk_branch gcc_pcie_0_pipe_clk =',['.halt_reg = 0x7b03c','.enable_reg = 0x62008','.enable_mask = BIT(4)']),
                ('clk_branch gcc_aggre_noc_pcie_0_axi_clk =',['.halt_reg = 0x7b08c','.enable_reg = 0x62000','.enable_mask = BIT(12)']),
                ('clk_branch gcc_pcie_0_phy_rchng_clk =',['.halt_reg = 0x7b044','.enable_reg = 0x62000','.enable_mask = BIT(22)']),
                ('clk_rcg2 gcc_pcie_0_phy_rchng_clk_src =',['.cmd_rcgr = 0x7b048'])]:
    part=src.split(n,1)[1].split('\n};',1)[0]
    assert all(t in part for t in terms),n
print('PASS Thor FDT/stock PCIe0 external PIPE and parking sources; NoC and RCHNG observation registers')
