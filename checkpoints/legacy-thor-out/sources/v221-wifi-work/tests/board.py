import json,runpy,re,struct
from pathlib import Path
root=Path(__file__).resolve().parents[1]; out=root.parent
d=out/'v220-unified/device'
fdt=runpy.run_path(str(d/'scripts/prepare-pong-wifi.py'))
nodes=fdt['fdt_nodes']((out/'v221-intake/recovery-live.dtb').read_bytes())
cells=fdt['cells']
own=json.loads((d/'configs/pong-wifi-sm8475.json').read_text())
cn=nodes['/soc/qcom,cnss-qca6490@b0000000'];pc=nodes['/soc/qcom,pcie@1c00000'];gcc=next((k for k in nodes if 'clock-controller@100000' in k or 'gcc@100000' in k),None)
print('gcc',gcc,cells(nodes[gcc],'reg') if gcc else None)
ph={cells(v,'phandle')[0]:(k,v) for k,v in nodes.items() if 'phandle' in v}
def string(v):return v.rstrip(b'\0').decode(errors='replace').replace('\0',',')
for k in ['compatible','reg-names','reg','perst-gpio','wake-gpio','iommus','iommu-map','qcom,smmu-sid-base','qcom,ep-latency','clock-names','qcom,target-link-speed','interconnect-names','qcom,phy-status-offset','qcom,phy-power-down-offset','power-domains','interrupt-names']:
    if k in pc:print('RC',k,string(pc[k]) if 'names' in k or k=='compatible' else cells(pc,k))
print('PHY sequence equals Pong', [list(x) for x in zip(*[iter(cells(pc,'qcom,phy-sequence'))]*3)]==own['pcie']['phy_sequence'])
for ent in own['rails']:
    supply=ent['supply']; key=supply+'-supply';cfg='qcom,'+supply+'-config'
    if key in cn:
        name,node=ph[cells(cn,key)[0]]
        print('supply',supply,name,string(node.get('regulator-name',b'')),'Thor config',cells(cn,cfg) if cfg in cn else None,'Pong',ent['resource'],ent['request'])
    else: print('supply',supply,'ABSENT as regulator ref','Pong',ent['resource'],ent['request'], 'scalar', cells(cn,'qcom,vreg_ipa') if 'qcom,vreg_ipa' in cn else None)
for key in ('wlan-en-gpio','qcom,bt-en-gpio','qcom,sw-ctrl-gpio','qcom,xo-clk-gpio','qcom,wlan-rc-num'):print('CNSS',key,cells(cn,key))
print('Pong contains',own['pcie']['target_link_speed_source'])
