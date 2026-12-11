import base64,hashlib,json,re,subprocess,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parents[1];out=root.parent
tree=json.loads((out/'v185-modem-staging/stock-tree.json').read_text())
entry=next(e for e in tree['tree'] if e['path']=='drivers/clk/qcom/gcc-waipio.c')
with urllib.request.urlopen(urllib.request.Request(entry['url'],headers={'Accept':'application/vnd.github+json','User-Agent':'Thor-WiFi-board-audit'}),timeout=8) as r:
    src=base64.b64decode(json.load(r)['content'])
assert hashlib.sha1(b'blob '+str(len(src)).encode()+b'\0'+src).hexdigest()==entry['sha']
s=src.decode()
for name,off in [('gcc_pcie_0_cfg_ahb_clk',0x7b030),('gcc_pcie_0_mstr_axi_clk',0x7b028),('gcc_pcie_0_slv_axi_clk',0x7b020),('gcc_pcie_0_pipe_clk',0x7b03c)]:
    t=re.search(r'struct clk_branch '+name+r'\s*=\s*\{(.*?)\n\};',s,re.S)
    assert t and int(re.search(r'\.halt_reg\s*=\s*(0x[0-9a-fA-F]+)',t[1])[1],0)==off,name
    print(name,hex(off))
print('vendor source git blob',entry['sha'])
