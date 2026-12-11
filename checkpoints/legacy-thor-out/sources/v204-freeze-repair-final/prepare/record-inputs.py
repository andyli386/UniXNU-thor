"""Tie release inputs to the exact control, candidate, sources, and compiled kernel units."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

out = Path(__file__).resolve().parents[1]
thor = out.parent
parent = thor / "v203-display-120hz"
source = Path("build-tree/.cache/xnu-work")
telemetry = thor / "v204-freeze-telemetry"
gpu = (out / "prepare/gpu-source").resolve(strict=True)
H = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
gpu_product = json.loads((gpu/"products.json").read_bytes())
bridge = "PongMetalBridge.dylib"
assert H(parent/"runtime"/bridge) == gpu_product["control"]["sha256"] == H(gpu/"control"/bridge)
assert H(out/"runtime"/bridge) == gpu_product["candidate"]["sha256"] == H(gpu/"candidate"/bridge)
for name,field in (("NativeBridgeMetalFrontend.mm","source_sha256"),("PongMetalFrontend.o","object_sha256")):
    for role in ("control","candidate"):
        assert H(gpu/role/name) == gpu_product[role][field]
assert (gpu/"matrix.status").read_text().strip()=="0"
assert (gpu/"build.status").read_text().strip()=="0"
assert all(count==12 for variants in json.loads((gpu/"preflight-results.json").read_bytes()).values() for count in variants.values())
console = "libpong-console-v204.dylib"
assert H(out/"runtime"/console) == H(telemetry/console)
old, new = parent/source, out/source
translate = {"bsd/kern/kern_exec.c":"bsd/DEVELOPMENT/kern_exec.o"}
extra = out/"prepare/extra.json"
extras = json.loads(extra.read_bytes()) if extra.exists() else {}
translate.update(extras.get("kernel_units",{}))
units={rel:dict(sha256=H(new/rel),parent_sha256=H(old/rel),object=obj) for rel,obj in translate.items()}
deps = ("thor_console_v172_payload.h","thor_metal_pool_payload.h")
runtime = json.loads((out/"runtime/final-inputs.json").read_bytes())
data=dict(
    compositor="Honor completion wait refusals, avoid serial-queue handler cycles, and wait for a published submission decision before entering the native wait",
    diagnostics="Record distinct reversal onsets and use an actual monotonic capture start and finish",
    gpu_product=gpu_product,
    gpu_tests=json.loads((gpu/"test-results.json").read_bytes()),
    gpu_submission_tests=json.loads((gpu/"preflight-results.json").read_bytes()),
    gpu_patches={p.name:H(p) for p in sorted(gpu.glob("*.patch"))},
    telemetry_evidence={n:H(telemetry/n) for n in ("regression.log","idle-regression.log","rebuild.log","0001-capture-reversed-swipe-and-scanout.patch")},
    telemetry_sources={p.name:H(p) for p in sorted(telemetry.glob("*")) if p.suffix in {".c",".h"}},
    kernel_units=units, headers={name:H(new/"bsd/kern"/name) for name in deps},
    runtime=runtime,
)
if extras:
    data["additional_changes"]=extras
(out/"changes.json").write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
