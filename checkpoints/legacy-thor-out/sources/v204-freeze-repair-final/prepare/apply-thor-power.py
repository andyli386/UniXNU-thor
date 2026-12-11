"""Apply the approved Thor RPMh change only to the isolated v204 device tree."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

out = Path(__file__).resolve().parents[1]
data = out.parent / "v204-rpmh-active"
base = out.parent / "v203-display-120hz/device"
patch = data / "0001-use-thor-active-rpmh-tcs.patch"
assert hashlib.sha256(patch.read_bytes()).hexdigest() == sys.argv[1]
orig = ["drivers/PongPower/PongPlatformResources.cpp","drivers/PongPower/ThorActiveTcs.h","drivers/PongPower/README.md"]
before = lambda p:hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
for rel in orig:
    assert before(base/rel) == before(out/"device"/rel)
subprocess.run(["git","apply","--check",str(patch)],check=True,cwd=out)
subprocess.run(["git","apply",str(patch)],check=True,cwd=out)
for rel in orig:
    assert before(data/"device"/rel) == before(out/"device"/rel)
record = dict(
    summary="Use empty Thor APSS DRV2 ACTIVE slots for existing power votes. Require a fresh ACK, retain an ambiguous transaction, and keep PAS4 auth gated.",
    patch_sha256=sys.argv[1],
    device_sources={r:dict(sha256=before(out/"device"/r),parent_sha256=before(base/r)) for r in orig},
    linked_functions=["__ZN12_GLOBAL__N_17rawVoteEjj"],
    present_markers=["THOR RPMH V204:", "auth-gated icc=baseline-unknown"],
)
(out/"prepare/extra.json").write_text(json.dumps(record,indent=2)+"\n")
