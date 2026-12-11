"""Validate the clock-reference evidence from the v223 hardware log."""
import re

record = re.compile(
    r"THOR WLAN V223: pcie0=([a-z-]+) cx=(\d+) xo=(\d+) bus=([a-z-]+) "
    r"running=(0x[0-9a-f]+) before=(0x[0-9a-f]+) active=(0x[0-9a-f]+) after=(0x[0-9a-f]+) "
    r"owned=([01]) ref_restored=([01]) bus_restored=([01]) aux_cmd=(0x[0-9a-f]+) "
    r"aux_cfg=(0x[0-9a-f]+) aux=(0x[0-9a-f]+) core_reset=(0x[0-9a-f]+) pipe_mux=(0x[0-9a-f]+)")
failed_bus = {"invalid-handoff","existing-vote-off","domain-timeout","domain-vote-failed",
              "gate-handoff-changed","gate-vote-failed","clock-timeout","child-restore-failed"}
def verify(lines,stock_verified_at):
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
        if bus=="child-restore-failed" and (bus_restored or restored or not owned):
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

