"""Validate the clock-reference evidence from the v223 hardware log."""
import re

record = re.compile(
    r"THOR WLAN V223: pcie0=([a-z-]+) cx=(\d+) xo=(\d+) bus=([a-z-]+) "
    r"running=(0x[0-9a-f]+) before=(0x[0-9a-f]+) active=(0x[0-9a-f]+) after=(0x[0-9a-f]+) "
    r"owned=([01]) ref_restored=([01]) bus_restored=([01]) aux_cmd=(0x[0-9a-f]+) "
    r"aux_cfg=(0x[0-9a-f]+) aux=(0x[0-9a-f]+) core_reset=(0x[0-9a-f]+) pipe_mux=(0x[0-9a-f]+)")
failed_bus = {"invalid-handoff","existing-vote-off","domain-timeout","domain-vote-failed",
              "gate-handoff-changed","gate-vote-failed","clock-timeout","child-restore-failed"}
def verify_reference(lines,stock_verified_at,retained_aux):
    hits=[(t,s) for t,s in lines if s.startswith("THOR WLAN V223:")]
    if not hits: return {"state":"no-reference-receipt"}
    if len(hits)!=1: raise ValueError("duplicate reference stage")
    t,s=hits[0]
    if s=="THOR WLAN V223: pcie0=host-map-unavailable":
        return {"state":"host-map-unavailable","at_us":t}
    if stock_verified_at is None or t<stock_verified_at:raise ValueError("reference before firmware")
    m=record.fullmatch(s)
    if not m:raise ValueError("invalid refclk record")
    state,cx,xo,bus=m.groups()[:4]
    running,before,active,after,owned,restored,bus_restored,*snap=[int(v,0) for v in m.groups()[4:]]
    if cx=="0" or int(xo)!=3 or any(x>0xffffffff for x in [int(cx),running,before,active,after,*snap]):
        raise ValueError("parents or register width")
    if bus not in failed_bus|{"not-started","bus-clocked"} or running&~0x27:raise ValueError("invalid bus status")
    branch_states={"ref-clocked","ref-timeout","ref-vote-unconfirmed","ref-unreadable"}
    if state in branch_states:
        if bus not in ("bus-clocked","child-restore-failed") or running!=0x27:
            raise ValueError("parent bus unavailable")
        if before!=0xffffffff and owned!=(not bool(before&1)):raise ValueError("clock ownership")
        if before==0xffffffff and (owned or state!="ref-unreadable"):raise ValueError("reference handoff")
        if state=="ref-clocked" and (active==0xffffffff or active&0x80000001!=1):
            raise ValueError("reference vote lacks physical gate status")
        if restored and (after==0xffffffff or (after^before)&(0x80000001 if owned else 1)):
            raise ValueError("reference restoration mismatch")
        if bus=="child-restore-failed" and (bus_restored or restored or (not owned and not retained_aux)):
            raise ValueError("invalid retention on release failure")
    elif state in ("ref-map-unavailable","bus-unavailable","prior-bus-unrestored"):
        if state=="ref-map-unavailable" and bus!="not-started":raise ValueError("unmapped reference was exercised")
        if state=="bus-unavailable" and bus not in failed_bus:raise ValueError("missing parent bus error")
        if owned or restored or any(x!=0xffffffff for x in [before,active,after,*snap]):
            raise ValueError("unexercised reference supplied hardware data")
    else:raise ValueError("unknown reference stage")
    return dict(state=state,at_us=t,owner=bool(owned),xo_ack=int(xo),bus=bus,
                reference_restored=bool(restored),bus_restored=bool(bus_restored),
                aux_cmd=hex(snap[0]),aux_cfg=hex(snap[1]),aux_branch=hex(snap[2]),
                core_reset=hex(snap[3]),pipe_mux=hex(snap[4]))


word = r'(0x[0-9a-f]+|0)'
aux_record = re.compile(r'THOR WLAN V224: aux=([a-z-]+) mx=(\d+)/(\d+) cx=(\d+)/(\d+) cfg=' +
                        word+' initial_vote='+word+' active_vote='+word+' root='+word+' cbcr='+word+' final_vote='+word+
                        r' owned=([01]) restored=([01])')
absent=0xffffffff
def verify(lines,stock_verified_at):
    entries=[(t,s) for t,s in lines if s.startswith('THOR WLAN V224:')]
    if not entries:return verify_reference(lines,stock_verified_at,False)
    if len(entries)!=1:raise ValueError('multiple aux stages')
    t,s=entries[0]
    m=aux_record.fullmatch(s)
    if not m:raise ValueError('invalid aux record')
    state=m[1]
    mx,mmin,cx,cmin,source,initial,active,root,cbcr,after,owned,restored=[int(n,0) for n in m.groups()[1:]]
    exercised={'aux-clocked','aux-timeout','aux-vote-unconfirmed','source-changed'}
    if state not in exercised|{'not-run','rails-unconfirmed','source-unconfirmed','bus-vote-unconfirmed'}:
        raise ValueError('unknown aux state')
    if any(v>absent for v in (mx,cx,source,initial,active,root,cbcr,after)) or mmin>255 or cmin>255:
        raise ValueError('aux readback outside register/firmware range')
    if state in exercised:
        if not (0<mmin<=mx<=255 and 0<cmin<=cx<=255) or source==absent or source&0x3700 or source&31>1:
            raise ValueError('no confirmed supplies / XO source')
        if initial==absent or initial&0x27!=0x27 or owned!=int(not bool(initial&8)):
            raise ValueError('invalid AUX gate handoff')
        expected_restore=after!=absent and (after^initial)&8==0
        if bool(restored)!=expected_restore:raise ValueError('AUX vote restoration mismatch')
        if state=='aux-clocked' and not (active!=absent and active&0x2f==0x2f and not root&0x800000f1 and not cbcr&0x80000000):
            raise ValueError('missing physical AUX root or branch')
    elif any(v!=absent for v in (active,root,cbcr,after)) or owned or restored:
        raise ValueError('unattempted AUX stage contains dynamic vote')
    elif state in ('not-run','rails-unconfirmed') and (source!=absent or initial!=absent):
        raise ValueError('register access before prerequisites')
    elif state=='source-unconfirmed' and initial!=absent:
        raise ValueError('vote read before confirming source')
    if state in ('source-unconfirmed','bus-vote-unconfirmed') and not (0<mmin<=mx<=255 and 0<cmin<=cx<=255):
        raise ValueError('aux source read without voltage')
    retained=bool(owned and not restored)
    ref=verify_reference(lines,stock_verified_at,retained)
    if ref.get('at_us',t+1)>t:raise ValueError('AUX without preceding reference record')
    if state=='not-run' and ref['state']=='ref-clocked':raise ValueError('missing AUX attempt in live reference callback')
    if state!='not-run' and ref['state']!='ref-clocked':raise ValueError('aux gate without physical reference')
    if retained and (ref['bus']!='child-restore-failed' or ref['reference_restored'] or ref['bus_restored']):
        raise ValueError('unrestored AUX vote dropped parent')
    ref['aux_clock']=dict(state=state,at_us=t,mx_ack=mx,mx_min=mmin,cx_ack=cx,cx_min=cmin,
                          owner=bool(owned),restored=bool(restored),rate_hz=19200000 if state=='aux-clocked' else None,
                          cfg=hex(source),before=hex(initial),active=hex(active),root=hex(root),branch=hex(cbcr),after=hex(after))
    return ref
