"""Assemble and independently verify a v204 compact boot image from the published v203 C."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import tomllib

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
PARENT = ROOT / "v203-display-120hz"
prev = runpy.run_path(str(PARENT / "package-v203.py"))
pack, fat = prev["pack"], prev["fat"]
sha, sha_file, check = prev["sha"], prev["sha_file"], prev["check"]
sections, volume, read = prev["sections"], prev["volume"], prev["read"]
json_bytes, compact = prev["json_bytes"], prev["compact"]
FULL = prev["FULL"]
BASE = PARENT / "boot-thor-unixnu-v203-c-metal-cpu-present.img"
BASE_SHA = "3ab5a156868d08b1c2082d03b64f28010ce19af6664bdca3fb48b5bfb0d286af"
IMAGE = OUT / "boot-thor-unixnu-v204-metal-cpu-present.img"
KERNEL = OUT / "kernel/kernel-ipados18-thor.macho"
TITLE = "Thor v204 - Metal compositor, CPU display copy"
MACHO = pack["PREV"]["PREV"]["MACHO"]
prior = json.loads((PARENT / "BUILD-C.json").read_bytes())
receipt = json.loads((OUT / "runtime/final-inputs.json").read_bytes())


def contents():
    src = volume(BASE)
    menu, args = pack["new_menu"](read(src, "TOML"), dict(title=TITLE, replace_args={}))
    old = json.loads(read(src, "MANIFEST"))
    check(old["boot_args"] == args and len(args.encode()) == 1022, "v203 C arguments changed")
    library = Path(receipt["diagnostic_stage_path"]).name
    manifest = dict(old, version=204, purpose=TITLE, release_variant="metal-cpu-present",
                    candidate_parent=BASE_SHA,
                    candidate_change="Publish the Metal submission outcome before a native wait, prevent completion-handler cycles, capture a reversed swipe, and use Thor ACTIVE TCS slots for existing power votes.",
                    config_change=dict(append_args=[], remove_args=[], replace_args={}), boot_args=args,
                    diagnostic_stage_path=receipt["diagnostic_stage_path"],
                    diagnostic_sha256=receipt["payloads"][library]["sha256"],
                    diagnostic_uuid=receipt["payloads"][library]["uuid"],
                    runtime_directory=receipt["pool_path"], runtime_source="v204 Metal bridge and v200 Turnip",
                    bridge_sha256=receipt["payloads"]["PongMetalBridge.dylib"]["sha256"],
                    bridge_uuid=receipt["payloads"]["PongMetalBridge.dylib"]["uuid"],
                    kernel_source=str(KERNEL), kernel_sha256=sha_file(KERNEL),
                    hardware_validated=False, flash_performed=False, fastboot_boot_performed=False)
    return menu, json_bytes(manifest)


def runtime(kern):
    files = dict(receipt["payloads"])
    files["thor-apps-install"] = prior["runtime"]["thor-apps-install"]
    old_console = Path(json.loads((PARENT / "runtime/final-inputs.json").read_bytes())["diagnostic_stage_path"]).name
    console, bridge = "libpong-console-v204.dylib", "PongMetalBridge.dylib"
    check(set(files) == (set(prior["runtime"]) - {old_console}) | {console}, "component inventory")
    result = {}
    for name, record in files.items():
        path = (ROOT / "v151-balanced-rows/runtime" if name == "thor-apps-install" else OUT / "runtime") / name
        data = path.read_bytes()
        check(kern.count(data) == 1 and sha(data) == record["sha256"] and len(data) == record["bytes"], name)
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(path)], check=True)
        info = MACHO(data)
        check(info["uuid"] == record["uuid"], name + " UUID")
        if name == console:
            check(info["install_name"] == "/pong/" + console, "console linkage")
        elif name == bridge:
            check(info["install_name"] == "@rpath/" + bridge, "bridge linkage")
        else:
            check(prior["runtime"][name]["sha256"] == sha(data), "unauthorized payload delta " + name)
        result[name] = dict(sha256=sha(data), bytes=len(data), uuid=info["uuid"], offset=kern.index(data))
    pool = receipt["pool_path"]
    check(pool == "/private/var/thor-metal-pool-v204-" + result[bridge]["sha256"][:16], "bridge content-addressed path")
    cpath = receipt["diagnostic_stage_path"]
    check(cpath == "/private/var/thor-console-v204/" + console, "console path")
    for msg in ("native-metal: waitUntilCompleted refused inside its own completed handler", "native-metal: waitUntilCompleted refused: %@",
                "native-metal: waitUntilCompleted refused on its serial completion queue", "waitForSubmissionDecision") :
        check(msg.encode() in (OUT / "runtime" / bridge).read_bytes(), "bridge implementation marker")
    for marker in (pool + "/" + bridge, pool + "/libvulkan_freedreno.dylib", "DYLD_LIBRARY_PATH=" + pool, cpath):
        check(marker.encode() + bytes(1) in kern, "missing loaded path " + marker)
    for name in (old_console, bridge):
        check((PARENT / "runtime" / name).read_bytes() not in kern, "obsolete payload " + name)
    phase2 = ROOT / "v204-freeze-repair"
    check((phase2 / "runtime" / bridge).read_bytes() not in kern, "superseded v204 bridge embedded")
    old_phase2 = json.loads((phase2 / "runtime/final-inputs.json").read_bytes())
    check(("DYLD_LIBRARY_PATH=" + old_phase2["pool_path"]).encode() + bytes(1) not in kern, "superseded v204 lookup")
    old = json.loads((PARENT / "runtime/final-inputs.json").read_bytes())
    for marker in ("DYLD_LIBRARY_PATH=" + old["pool_path"], old["diagnostic_stage_path"]):
        check(marker.encode() + bytes(1) not in kern, "obsolete resolved path")
    for token in ("THOR CONSOLE V204: %s diagnostic armed", "THOR PAS4 SMP2P: phase=",
                  "THOR SOFTWARE PACE: ready at or after deadline=", "auth-gated icc=baseline-unknown"):
        check(token.encode() in kern, "missing current kernel marker " + token)
    return result


def inspect(image):
    check(sha_file(FULL) == prev["PARENT_FULL_SHA"] and sha_file(BASE) == BASE_SHA == prior["image_sha256"], "parent")
    prefix, off, length, signature = sections(image)
    original, original_off, original_len, original_sig = sections(BASE)
    prefix[12:16] = original[12:16]
    check(prefix == original and off == original_off and signature == original_sig, "changed v4 firmware/DTB/signature")
    check(length <= original_len + 1048576 and image.stat().st_size <= 100663296, "image capacity")
    dst, src = volume(image), volume(BASE)
    names = fat["fat_paths"](dst)
    check(names == fat["fat_paths"](src), "FAT inventory")
    hashes = {n:fat["fat_digest"](dst,n) for n in sorted(names) if not n.endswith("/")}
    allowed = {fat["KERNEL"], fat["TOML"], fat["MANIFEST"]}
    check({n for n,d in hashes.items() if fat["fat_digest"](src,n) != d} == allowed, "FAT content delta")
    menu, manifest = contents()
    check(read(dst,"TOML") == menu and read(dst,"MANIFEST") == manifest, "published configuration")
    config = tomllib.loads(menu.decode())
    pack["MENU"]["verify_abi"]()
    checks = pack["MENU"]["validate_menu"](config, json.loads(manifest))
    args = next(e["args"] for e in config["entry"] if e.get("type")=="xnu").split()
    check(config["boot"] == {"timeout":2,"default":"xnu"} and all(args.count(k)==1 for k in (
        "fb_hz=120","fb_copy=0","pong_metal=1","pong_adreno_start=1","pong_gpu_scanout=1")), "runtime mode")
    kern = read(dst,"KERNEL")
    check(kern == KERNEL.read_bytes() and sha(kern) != prior["kernel_sha256"], "published new kernel")
    result = runtime(kern)
    changes = json.loads((OUT / "changes.json").read_bytes())
    extra = changes.get("additional_changes", {})
    code = {}
    if extra.get("linked_functions"):
        functions = pack["PREV"]["PREV"]["functions"]
        keys = [name.encode() for name in extra["linked_functions"]]
        old = functions(read(src,"KERNEL"), keys)
        new = functions(kern, keys)
        for key in extra["linked_functions"]:
            check(new[key] != old[key], "unchanged linked implementation " + key)
            code[key] = dict(parent_sha256=old[key],sha256=new[key])
    for marker in extra.get("present_markers", []):
        check(marker.encode() in kern, "missing hardware driver marker " + marker)
    for marker in extra.get("absent_markers", []):
        check(marker.encode() not in kern, "obsolete hardware driver marker " + marker)
    for rel, record in extra.get("device_sources", {}).items():
        parent_file = PARENT / "device" / rel
        ancestor_hash = sha_file(parent_file) if parent_file.exists() else None
        check(sha_file(OUT / "device" / rel) == record["sha256"] and ancestor_hash == record["parent_sha256"], "driver source mismatch " + rel)
    with tempfile.NamedTemporaryFile(dir=OUT,suffix=".fat") as f:
        with image.open("rb") as source:
            source.seek(off)
            f.write(source.read(length))
        f.flush()
        subprocess.run(["/sbin/fsck_msdos","-n",f.name],check=True,stdout=subprocess.DEVNULL)
    return dict(version=204, image=IMAGE.name, image_sha256=sha_file(image), image_bytes=image.stat().st_size,
                parent_sha256=BASE_SHA, ramdisk_bytes=length, kernel_sha256=sha(kern), members=hashes,
                pool_path=receipt["pool_path"], diagnostic_path=receipt["diagnostic_stage_path"], runtime=result,
                boot_args=" ".join(args), argument_bytes=len(" ".join(args).encode()), final_menu=checks,
                changes=changes, linked_changes=code, hardware_validated=False, fsck_status=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("package","verify"))
    args = parser.parse_args()
    record = OUT / "BUILD-C.json"
    if args.action=="verify" or IMAGE.exists():
        result = inspect(IMAGE)
        check(result == json.loads(record.read_bytes()), "published build receipt")
    else:
        with tempfile.TemporaryDirectory(dir=OUT,prefix=".assembly-") as folder:
            tmp = Path(folder)
            full, candidate = tmp/"full.img", tmp/"compact.img"
            shutil.copyfile(FULL,full)
            menu, manifest = contents()
            (tmp/"menu").write_bytes(menu)
            (tmp/"manifest").write_bytes(manifest)
            for path, name in ((KERNEL,"KERNEL"),(tmp/"menu","TOML"),(tmp/"manifest","MANIFEST")):
                subprocess.run(["mcopy","-o","-i",volume(full),str(path),fat[name]],check=True)
            compact(full,candidate)
            result = inspect(candidate)
            (tmp/"receipt").write_bytes(json_bytes(result))
            os.replace(tmp/"receipt",record)
            os.link(candidate,IMAGE)
    print(json_bytes(result).decode(),end="")


if __name__ == "__main__":
    main()
