"""Inspect one saved, read-only Thor capture. No device operations."""
import argparse
import json
from pathlib import Path
import runpy
import sys
import uuid

OUT = Path(__file__).resolve().parents[1]
old = runpy.run_path(str(OUT / "v205-software-display/verify-software-trial.py"))
reader = old["common"]
clock = runpy.run_path(str(OUT / "v206-cadence/console-clock.py"))

def analyze(capture, boot):
    rows = reader["records_for"](capture)
    lines, current, following = clock["console"](capture, rows, boot)
    stacks = reader["snapshots"](capture, rows, boot)
    raster = old["app_stacks_and_raster"](capture, rows, boot, stacks)
    events = old["image_journal"](capture, rows, boot)
    receipt = old["assess"](lines, "private", stacks, events)
    layerhost = [at for at,line in lines if line == "THOR SW V208: backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec"]
    missing = [k for k in ("native_size_software_refresh", "private_backend", "policy", "backboardd_policy_diagnostic",
                           "cpu_copy") if k not in receipt["receipts"]]
    if not current or set(current.values()) != {boot}:
        missing.append("all current console UUIDs must match the requested trial")
    if not raster:
        missing.append("a sampled instruction in the 22H374 backboardd software rasterizer")
    if not layerhost:
        missing.append("LayerHost policy applied at backboardd exec")
    if receipt["writer_windows"] < 2:
        missing.append("two compositor write windows")
    contradictions = sorted(set(receipt["mismatches"]) - {"private CP and shared ARC receipt ordering", "modem observed no inherited ARC parent vote"})
    return dict(boot=boot, current_console=current, subsequent_console_boots=following,
                mode="contradicted" if contradictions else "incomplete" if missing else "verified",
                missing=missing, contradictions=contradictions,
                layerhost_exec_us=layerhost, frame_write_windows=receipt["writer_windows"],
                observed_desktop_frames=receipt["total_observed_desktop_frames"],
                raster_sample_count=len(raster), first_raster_sample=raster[0] if raster else None,
                receipts={k:v for k,v in receipt["receipts"].items() if k not in ("modem_retained_parent_vote", "modem_no_parent_vote")},
                stability="requires user-visible result", delivered_120_fps="unmeasured")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture", type=Path)
    ap.add_argument("boot", type=uuid.UUID)
    args = ap.parse_args()
    result = analyze(args.capture, str(args.boot).upper())
    print(json.dumps(result, indent=2))
    sys.exit({"verified":0,"incomplete":2,"contradicted":3}[result["mode"]])
