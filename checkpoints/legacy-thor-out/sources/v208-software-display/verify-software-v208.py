#!/opt/homebrew/bin/python3.13
"""Validate the active v208 software-display boot using the recovered evidence and current build receipt."""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
import uuid
from pathlib import Path


def load_evidence_parser(root):
    filename = root.parent / "v205-software-display/verify-software-trial.py"
    spec = importlib.util.spec_from_file_location("thor_software_capture", filename)
    evidence = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evidence)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("boot", type=uuid.UUID, help="the trial's Darwin boot UUID")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    build = root / "BUILD-private.json"
    receipt = json.loads(build.read_bytes())
    parent = json.loads((root.parent / "v207-software-display/BUILD-private.json").read_bytes())
    if not (receipt["image"] == "boot-thor-unixnu-v208-software-display.img" and receipt["parent_sha256"] == parent["image_sha256"]
            and receipt["mode"] == "private" and receipt["boot_args"] == parent["boot_args"]
            and receipt["kernel_sha256"] != parent["kernel_sha256"] and receipt["source"]["version"] == 208):
        raise ValueError("unexpected v208 release receipt")

    evidence = load_evidence_parser(root)
    def release_mode(record):
        if record != receipt:
            raise ValueError("unexpected build record")
        return receipt["mode"]
    evidence.receipt_mode = release_mode
    import runpy
    clock = runpy.run_path(str(root.parent/"v206-cadence/console-clock.py"))
    evidence.common["console"] = clock["console"]
    boot = str(args.boot).upper()
    result = evidence.verify(args.capture, build, boot)
    rows = evidence.common["records_for"](args.capture)
    lines, _, _ = evidence.common["console"](args.capture, rows, boot)
    matches = {}
    for tag, token in receipt["source"]["trial_markers"].items():
        hits = [(t,l) for t,l in lines if token in l]
        if hits:
            matches[tag] = dict(count=len(hits), first=hits[0], last=hits[-1])
        else:
            result["missing"].append("v208 real-boot marker " + tag)
    result["v208_trial_markers"] = matches
    result["observed_mode"] = "mismatch" if result["mismatches"] else "incomplete" if result["missing"] else "matched"
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return {"mismatch":3, "incomplete":2,"matched":0}[result["observed_mode"]]

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError) as error:
        print(json.dumps({"observed_mode":"incomplete","error":str(error)}))
        sys.exit(2)
