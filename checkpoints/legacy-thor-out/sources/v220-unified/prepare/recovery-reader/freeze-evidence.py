#!/usr/bin/env python3
"""Classify freeze journals and stack snapshots using the copied APFS recovery manifest."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import uuid

base = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("journal", base / "read-stall-events.py")
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)
STACK_PATHS = [f"{folder}/ThorSwipeStack-{role}-{slot}.txt"
               for folder in ("logs", "mobile/Library/Logs")
               for role in ("SpringBoard", "backboardd") for slot in range(20)]
STACK_PATHS += [s.replace("/ThorStall-", "/ThorStall-v220-").replace("/ThorSwipeStack-", "/ThorSwipeStack-v220-") for s in STACK_PATHS]
PATHS = journal.RECOVERY_PATHS + STACK_PATHS
identity = re.compile(rb"(BEGIN|END) role=(SpringBoard|backboardd) boot=([A-Fa-f0-9-]{36}) pid=(\d+) event=(\d+) reason=([1-9]|10|11)\n")


def stack_meta(data, filename, target):
    lines = data.splitlines(keepends=True)
    first = identity.fullmatch(lines[0]) if lines else None
    if not first or first[1] != b"BEGIN":
        return {"state": "incomplete-header"}
    try:
        boot = str(uuid.UUID(first[3].decode())).upper()
    except ValueError:
        return {"state": "invalid-boot"}
    role = first[2].decode()
    filename = filename.replace("ThorSwipeStack-v220-", "ThorSwipeStack-", 1)
    kind, slot = filename.removesuffix(".txt").rsplit("-", 1)
    if kind != "ThorSwipeStack-" + role or int(slot)//2 != {1:0, 2:1, 3:1, 4:2, 5:3, 6:4, 7:5, 8:6, 9:7, 10:8, 11:9}[int(first[6])]:
        return {"state": "wrong-role-or-slot"}
    last = identity.fullmatch(lines[-1])
    complete = bool(last and last[1] == b"END" and first.groups()[1:] == last.groups()[1:])
    focus={}
    if int(first[6]) >= 7:
        kind=b"EXEC " if int(first[6])>=10 else b"FOCUS "
        metadata=next((re.fullmatch(kind+rb"app_pid=(\d+) sample_us=(\d+)\n",l) for l in lines if l.startswith(kind)),None)
        if metadata:
            stage="exec-image" if kind==b"EXEC " else "foreground" if int(first[6])==9 else "launch-or-foreground"
            focus={"target_stage":stage, "app_pid":int(metadata[1]),"sample_us":int(metadata[2])}
        if complete and (not focus or not 0<focus["app_pid"]<=131071 or focus["sample_us"]<int(first[5])):
            return {"state":"invalid-focus-metadata"}
    return {**focus,"state": "complete" if complete else "incomplete", "boot": boot, "role": role,
            "pid": int(first[4]), "event": int(first[5]), "reason": int(first[6]),
            "requested_boot": target is None or target == boot,
            "thread_rows": sum(line.startswith(b"THREAD ") and line.endswith(b"\n") for line in lines)}


def report(capture, boot=None):
    manifest = json.loads((capture/"manifest.json").read_text())
    rows = manifest["volumes"]["Data"].get("freeze_files", [])
    # v201-v204 inventories predate the app-switch slot pair. Never treat a
    # partially collected new inventory as an older one.
    schema=manifest["volumes"]["Data"].get("freeze_schema")
    slots={None:8,205:10,208:14,210:20,220:20}[schema]
    seen={r["path"] for r in rows}
    expected = [p for p in PATHS if (schema == 220 or "-v220-" not in p) and
                (p in journal.RECOVERY_PATHS or int(Path(p).stem.rsplit("-",1)[1]) < slots)]
    if len(seen)!=len(rows) or seen!=set(expected):
        raise ValueError("capture did not inventory all expected freeze paths")
    out = {"recovery_boot":manifest["boot_id"], "requested_darwin_boot": boot,
           "files": {}, "events": [], "salvage_events": []}
    for row in rows:
        rel = row["path"]
        if not row["exists"]:
            out["files"][rel] = {"state":"missing"}; continue
        if "sha256" not in row:
            out["files"][rel] = {"state":"not-collected", "bytes":row.get("bytes")}; continue
        p = capture/"Data"/rel
        data = p.read_bytes()
        if len(data)>65536 or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"raw capture changed: {rel}")
        bounds = row["crash_replay"]
        recovered = bounds["recovered"]
        n = recovered["length"] if recovered is not None else 0
        if n < 0 or n > len(data) or (recovered and (recovered["offset"] or
                hashlib.sha256(data[:n]).hexdigest() != recovered["sha256"])):
            raise ValueError(f"invalid recovery boundary: {rel}")
        info = {"state":"collected", "bytes":len(data), "boundary_state":bounds["state"],
                "recovery_eof":n, "sha256":row["sha256"]}
        if rel in journal.RECOVERY_PATHS:
            role = p.stem.removeprefix("ThorStall-").removeprefix("v220-")
            counts, events = journal.read_events(p, role, boot)
            info.update({field: counts[field] for field in ("partial_tail_bytes", "invalid_slots")})
            for e in events:
                field = "events" if (e["slot"]+1)*journal.SLOT_BYTES <= n else "salvage_events"
                out[field].append(dict(e,file=rel))
        else:
            info["snapshot"] = stack_meta(data[:n],p.name,boot)
            if n != len(data):
                info["physical_stream_snapshot"] = stack_meta(data,p.name,boot)
        out["files"][rel] = info
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture", type=Path)
    ap.add_argument("--boot", type=uuid.UUID, help="Darwin boot of interest")
    a = ap.parse_args()
    print(json.dumps(report(a.capture,str(a.boot).upper() if a.boot else None), indent=2))
