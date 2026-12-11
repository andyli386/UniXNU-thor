"""Validate the PCIe0 clock and local-vote readbacks reported by Thor."""
import re
prefix='THOR WLAN V222: pcie0='
gates=0x27
states={'parent-unavailable','invalid-handoff','existing-vote-off','domain-vote-failed','domain-timeout',
        'gate-handoff-changed','gate-vote-failed','clock-timeout','bus-clocked'}
pattern=re.compile(r'([a-z-]+) cx=(\d+) gdsc=(0x[0-9a-f]+) powered=(0x[0-9a-f]+) collapse=(0x[0-9a-f]+) gates=(0x[0-9a-f]+) power_vote=([01]) acquired=(0x[0-9a-f]+) running=(0x[0-9a-f]+) end_collapse=(0x[0-9a-f]+) end_gates=(0x[0-9a-f]+) restored=([01])')
def summarize(lines,wifi):
    rows=[(at,s[len(prefix):]) for at,s in lines if s.startswith(prefix)]
    if not rows:return {'state':'no-host-receipt'}
    if len(rows)!=1:raise ValueError('ambiguous PCIe0 attempts')
    at,line=rows[0]
    if len(wifi['firmware'])!=1 or wifi['firmware'][0]['result']!='stock-match' or wifi['firmware'][0]['at_us']>at:
        raise ValueError('PCIe0 stage without verified stock WLAN firmware')
    if line=='host-map-unavailable':return {'state':line,'at_us':at}
    match=pattern.fullmatch(line)
    if not match or match[1] not in states:raise ValueError('invalid PCIe0 record')
    state=match[1]
    cx,domain,powered,collapse,gate0,owns,acquired,running,collapse1,gate1,restored=[int(x,0) for x in match.groups()[1:]]
    if any(v>0xffffffff for v in [cx,domain,powered,collapse,gate0,acquired,running,collapse1,gate1]):
        raise ValueError('out-of-range PCIe0 readback')
    if (acquired|running)&~gates:raise ValueError('foreign bus clock mask')
    if acquired & gate0:raise ValueError('previously held gate claimed')
    if state=='bus-clocked' and not (cx and domain!=0xffffffff and powered!=0xffffffff and
       powered&(1<<31) and running==gates and owns==(collapse&1) and acquired==gates&~gate0):
        raise ValueError('insufficient evidence for clocked domain')
    if restored and (gate1==0xffffffff or collapse1==0xffffffff or (gate0^gate1)&gates or (collapse^collapse1)&1):
        raise ValueError('restoration does not match local votes')
    return dict(state=state,at_us=at,cx_ack=cx,powered=hex(powered),acquired_mask=hex(acquired),running_mask=hex(running),restored=bool(restored))
