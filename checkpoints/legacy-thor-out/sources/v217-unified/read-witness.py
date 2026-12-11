"""Summarize scoped startup and bottom-edge records in a read-only Thor Recovery capture."""
from pathlib import Path
import argparse
import json
import re
import runpy
import uuid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("capture", type=Path)
parser.add_argument("boot", type=uuid.UUID)
args = parser.parse_args()
boot = str(args.boot).upper()
manifest = json.loads((args.capture/"manifest.json").read_text())
assert (args.capture/"capture.status").read_text().strip()=="0" and manifest["verified_zero_writes"] is True
assert manifest["volumes"]["Data"]["app_diagnostics_darwin_boot"].upper()==boot
decoder = runpy.run_path(str(Path(__file__).resolve().parents[1]/"v210-app-stall/read-stall-events.py"))
startup, readings, errors = set(), [], {}
for path in decoder["RECOVERY_PATHS"]:
    journal = args.capture/"Data"/path
    if not journal.is_file():
        continue
    role = journal.stem.removeprefix("ThorStall-")
    info,events = decoder["read_events"](journal,role,boot)
    if info["invalid_slots"] or info["partial_tail_bytes"]:
        errors[path] = {"invalid_slots":info["invalid_slots"],"partial_tail_bytes":info["partial_tail_bytes"]}
    for record in events:
        line = record["line"]
        if line.startswith("thor-swipe-v205 ") and " stage=startup " in line and " edge_probe=v217" in line:
            startup.add(role)
        if not line.startswith("thor-edge-main stage=queue-delayed "):
            continue
        kv = dict(re.findall(r'(\w+)=([^ ]+)',line))
        up,ping,first,second = (int(kv[k]) for k in ("up_us","ping_us","first_us","sample_us"))
        if role not in ("SpringBoard","backboardd") or not 0 < int(kv["app_pid"]) or not (0 < up <= ping and ping <= first-100000 and first <= second-100000):
            raise ValueError(f"invalid time or app fields in {path} slot {record['slot']}")
        kr=list(map(int,kv["kr"].split("/")))
        pc=[int(a,16) for a in kv["pc"].split("/")]
        lr=[int(a,16) for a in kv["lr"].split("/")]
        assert len(kr)==len(pc)==len(lr)==2
        readings.append(dict(role=role,role_pid=record["pid"],app_pid=int(kv["app_pid"]),release_us=up,ping_us=ping,first_us=first,sample_us=second,wait_ms=round((second-ping)/1000,2),mach_status=kr,pc=kv["pc"],lr=kv["lr"],journal=path,sequence=record["seq"]))
print(json.dumps(dict(boot=boot,verified_zero_writes=True,startup_marker_roles=sorted(startup),edge_queue_delays=readings,journal_damage=errors),indent=2))
