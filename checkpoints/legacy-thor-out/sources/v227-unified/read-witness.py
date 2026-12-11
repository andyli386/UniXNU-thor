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
volume = manifest["volumes"]["Data"]
reader = Path(__file__).resolve().parent / "prepare/recovery-reader"
if (volume.get("app_diagnostics_darwin_boot") or "").upper() != boot:
    rows = volume["files"]
    legacy = runpy.run_path(str(reader / "legacy_history.py"))["inventory"](args.capture, rows)
    current = runpy.run_path(str(reader / "history.py"))["inventory"](args.capture, rows)
    latest = runpy.run_path(str(reader / "history_v221.py"))["inventory"](args.capture, rows)
    v222 = runpy.run_path(str(reader / "history_v222.py"))["inventory"](args.capture, rows)
    v223 = runpy.run_path(str(reader / "history_v223.py"))["inventory"](args.capture, rows)
    v224 = runpy.run_path(str(reader / "history_v224.py"))["inventory"](args.capture, rows)
    v225 = runpy.run_path(str(reader / "history_v225.py"))["inventory"](args.capture, rows)
    v226 = runpy.run_path(str(reader / "history_v226.py"))["inventory"](args.capture, rows)
    v227 = runpy.run_path(str(reader / "history_v227.py"))["inventory"](args.capture, rows)
    if (boot != legacy["confirmed_v219"] and boot not in current["corroborated_v220"]
            and boot not in latest["corroborated_v221"] and boot not in v222["corroborated_v222"]
            and boot not in v223["corroborated_v223"]
            and boot not in v224["corroborated_v224"]
            and boot not in v225["corroborated_v225"]
            and boot not in v226["corroborated_v226"]
            and boot not in v227["corroborated_v227"]):
        raise ValueError("Requested boot is absent from both verified console histories")
report = runpy.run_path(str(reader / "freeze-evidence.py"))["report"](args.capture, boot)
startup, readings, errors = set(), [], {}
for path, info in report["files"].items():
    if info.get("invalid_slots") or info.get("partial_tail_bytes"):
        errors[path] = {key: info[key] for key in ("invalid_slots", "partial_tail_bytes")}
for record in report["events"]:
    path, role = record["file"], record["role"]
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
