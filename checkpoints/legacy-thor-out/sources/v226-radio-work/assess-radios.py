"""Summarize one identified Thor trial, including when a legacy boot followed it."""
from pathlib import Path
import argparse
import json
import re
import runpy
from uuid import UUID

admission=runpy.run_path(str(Path(__file__).resolve().parent.parent/"v225-radio-work/admission.py"))["admission"]
out=Path(__file__).resolve().parent.parent
channel=runpy.run_path(str(out/"v226-unified/verify-channel-receipt.py"))
protocol=channel["v209"]
clock=protocol["clock"]
def evaluate_wifi(lines):
    firmware=[]
    clocks=[]
    for at, msg in lines:
        if not msg.startswith("THOR WLAN V221: "):continue
        if match:=re.fullmatch(r"THOR WLAN V221: slot=([ab]) firmware=([a-z-]+) file=([A-Za-z_0-9.]+) verified=(\d+) commands=(\d+) blocks=(\d+)",msg):
            slot,state,name,n,commands,blocks=match.groups()
            n,commands,blocks=map(int,(n,commands,blocks))
            if firmware or n>3 or not commands<=blocks<=2048:raise ValueError("inconsistent WLAN firmware receipt")
            if state=="stock-match" and not (n==3 and name=="REGDB_XIAOMI.BIN" and commands):
                raise ValueError("incomplete Xiaomi firmware evidence")
            firmware.append(dict(at_us=at,slot=slot,result=state,last_file=name,verified_files=n,commands=commands,blocks=blocks))
        elif match:=re.fullmatch(r"THOR WLAN V221: pcie0=gcc-observed gdsc=(0x[0-9a-f]+) cfg-ahb=(0x[0-9a-f]+) master-axi=(0x[0-9a-f]+) slave-axi=(0x[0-9a-f]+) pipe=(0x[0-9a-f]+)",msg):
            clocks.append(dict(at_us=at,registers=dict(zip(("gdsc","cfg_ahb","master_axi","slave_axi","pipe"),match.groups()))))
        elif msg=="THOR WLAN V221: pcie0=gcc-map-unavailable":
            clocks.append(dict(at_us=at,result="map-unavailable"))
    return dict(firmware=firmware,pcie0=clocks)

def assess(capture,boot,release):
    m=json.loads((capture/"manifest.json").read_bytes())
    if (capture/"capture.status").read_text().strip()!="0" or not m["verified_zero_writes"]:
        raise ValueError("missing verified capture")
    inventory=runpy.run_path(str(capture/"history.py"))["inventory"](capture,m["volumes"]["Data"]["files"])
    if boot not in inventory.get("corroborated_v"+str(release),[]):raise ValueError("release and boot are not corroborated by both console histories")
    lines,latest,later=clock["console"](capture,clock["common"]["records_for"](capture),boot)
    vr=protocol["report_lines"](lines,boot)
    wlan=evaluate_wifi(lines)
    if release>=222:
        wlan["host"]=runpy.run_path(str(out/"v222-intake/wifi-receipt.py"))["summarize"](lines,wlan)
    if release>=223:
        stock = next((entry["at_us"] for entry in wlan["firmware"] if entry["result"]=="stock-match"), None)
        reference = runpy.run_path(str(out/"v225-wifi-work/tests/receipt.py"))["verify"]
        wlan["clock_reference"] = reference(lines, stock)
    pas = dict(vr["pas4"])
    if release >= 224:
        pas["admission"] = admission(lines, release)
        gate = pas["admission"]["gate"]
        if gate and gate["status"] == "blocked" and (pas["auth_confirmed"] or pas["ready_observed"]):
            raise ValueError("modem authentication or READY after blocked boot-trial admission")
    return dict(boot=boot,release=release,latest=latest,later_boots=later,version=vr["status"],pas=pas,channel=channel["analyze"](lines,vr),wlan=wlan)
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",type=Path);parser.add_argument("boot",type=UUID);parser.add_argument("release",type=int,choices=[220,221,222,223,224,225,226])
    a=parser.parse_args();print(json.dumps(assess(a.capture,str(a.boot).upper(),a.release),indent=2))
