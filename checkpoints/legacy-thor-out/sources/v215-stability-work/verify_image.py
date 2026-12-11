"""Read the v214 and v215 FAT filesystems and compare their active display policies."""
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib

out = Path(__file__).resolve().parents[1]
def image(n):
    root = out / f"v{n}-unified"
    receipt = json.loads((root / "unified-verification.json").read_bytes())
    img = root / receipt["image"]
    with img.open("rb") as src:
        sha = hashlib.file_digest(src, "sha256").hexdigest()
        assert sha == receipt["image_sha256"]
        src.seek(0)
        hdr = src.read(4096)
        assert hdr.startswith(b"ANDROID!")
        boot_kernel_size = int.from_bytes(hdr[8:12], "little")
        assert int.from_bytes(hdr[40:44], "little") == 4
        page = 4096
        start = page + ((boot_kernel_size+page-1)//page)*page
    # The ramdisk is a FAT filesystem; mtype opens the image read-only.
    fs = str(img) + "@@" + str(start)
    def member(name):
        return subprocess.check_output(["mtype", "-i", fs, "::/efi/unixnu/"+name])
    menu = tomllib.loads(member("unixnu.toml").decode())
    policy = json.loads(member("pong-boot-manifest.json"))
    assert menu["boot"] == {"default":"xnu","timeout":2}
    selected, = [e for e in menu["entry"] if e["id"] == menu["boot"]["default"]]
    assert selected["type"] == "xnu" and selected["args"] == policy["boot_args"] == receipt["boot_args"]
    kernel = member("payloads/kernel.macho")
    assert hashlib.sha256(kernel).hexdigest() == receipt["kernel_sha256"]
    assert len(policy["boot_args"].encode()) < 1024
    return dict(image_sha=sha, menu=menu, policy=policy, receipt=receipt, kernel=kernel,
                adt=member("payloads/kernel.macho.adt"), args=selected["args"].split())

if __name__ == "__main__":
    parent, target = image(214), image(215)
    gone = {"pong_gpu_scanout=1", "pong_metal=1"}
    new = {"pong_ui_software=1"}
    assert set(parent["args"])-set(target["args"]) == gone
    assert set(target["args"])-set(parent["args"]) == new
    assert [w for w in parent["args"] if w not in gone] == [w for w in target["args"] if w not in new]
    assert {"fb_hz=120","fb_copy=0","pong_adreno_start=1","pong_software_ui=1"} <= set(target["args"])
    assert target["policy"]["gpu_private_boot"] and not target["policy"]["graphics_runtime_active"]
    assert parent["adt"] == target["adt"]
    key = "THOR SW V208: backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec"
    assert key.encode() in target["kernel"] and key.encode() not in parent["kernel"]
    assert b"THOR UI V205: software compositor selected; custom graphics library pool disabled" in target["kernel"]
    assert b"THOR GPU V205: healthy kernel backend; raw and Metal services withheld for software display" in target["kernel"]
    console = "libpong-console-v205.dylib"
    baseline = parent["receipt"]["runtime"][console]
    diag = (out / "v214-unified/runtime" / console).read_bytes()
    assert target["kernel"].count(diag) == 1 and hashlib.sha256(diag).hexdigest() == baseline["sha256"]
    assert target["receipt"]["diagnostic_path"] == parent["receipt"]["diagnostic_path"]
    assert target["receipt"]["diagnostic_path"].encode()+b"\0" in target["kernel"]
    print(json.dumps(dict(boot_image_sha256=target["image_sha"], arguments_bytes=len(target["policy"]["boot_args"].encode()),
                          added=sorted(new), removed=sorted(gone), adt_sha256=hashlib.sha256(target["adt"]).hexdigest(),
                          identical_diagnostic_uuid=baseline["uuid"], signed_diagnostic_sha256=baseline["sha256"],
                          compiled_software_layerhost=key, hardware_validated=False), indent=2))
