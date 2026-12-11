"""Package and audit the single v214 boot image from its pinned v213 unified parent."""
import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import tomllib

root = Path(__file__).resolve().parent
base = root.parent / "v213-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
pinned_parent = "8d19bdc88b2e98faf95c44b174d509b5a589d1263ed7fbb3dc69c821ba1b2d6b"
release = "v214-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v214 - Display, dynamic CPU and cellular"
selectors = ("thor-pas4-probe", "thor-glink-version", "thor-glink-ipcrtr")


def read(path):
    return json.loads(path.read_bytes())


def configuration():
    parent = read(base / "unified-verification.json")
    assert read(base / "prepare/unified-replay.json") == parent
    old, firmware, signature, parent_id = decode(base / parent["image"])
    assert parent_id == pinned_parent == parent["image_sha256"]
    assert sha(old[kernel_member]) == parent["kernel_sha256"]
    runtime = read(root / "runtime/final-inputs.json")
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": {}})
    manifest = json.loads(old[manifest_member])
    assert manifest["version"] == 213 and manifest["release_variant"] == "v213-unified" and manifest["graphics_runtime_active"]
    assert manifest["boot_args"] == args == parent["boot_args"]
    selected = dict.fromkeys(selectors, 1)
    tree = api["parse_adt"](old[adt_member])
    assert all(tree["/chosen"][key] == value.to_bytes(4, "little") for key, value in selected.items())
    assert sha(old[adt_member]) == parent["adt_sha256"]
    assert manifest["config_change"] == dict(bootargs_changed=False, thor_cpu_default=1, chosen_selectors=selected)
    assert manifest["modem_trial"]["selected"] == selected
    scope = read(root / "prepare/scope.json")
    assert scope["parent_sha256"] == pinned_parent and scope["release"] == release
    assert scope["changes"] and all(isinstance(s, str) and s for s in scope["changes"])
    collector = scope.get("collector")
    metal = scope.get("metal")
    if metal:
        assert runtime["pool_path"] != manifest["runtime_directory"] == parent["pool_path"]
        manifest["runtime_directory"] = runtime["pool_path"]
    else:
        assert manifest["runtime_directory"] == runtime["pool_path"]
    if collector:
        assert collector["stage_path"] == runtime["diagnostic_stage_path"] != parent["diagnostic_path"]
        manifest["diagnostic_stage_path"] = collector["stage_path"]
        manifest["diagnostic_delta"] = collector["purpose"]

    else:
        assert manifest["diagnostic_stage_path"] == runtime["diagnostic_stage_path"]
    if collector or metal:
        metal_version = "v214" if metal else "v209"
        diagnostic_version = "v214" if collector else "v210"
        manifest["runtime_source"] = f"v212 signed Turnip, {metal_version} signed Metal and {diagnostic_version} signed diagnostics"
    for key, name in (("bridge", "PongMetalBridge.dylib"), ("turnip", "libvulkan_freedreno.dylib"),
                      ("diagnostic", "libpong-console-v205.dylib")):
        for field in ("sha256", "uuid"):
            expected = runtime["payloads"][name][field]
            entry = collector if key == "diagnostic" else metal if key == "bridge" else None
            if entry:
                assert expected == entry[field] != manifest[key + "_" + field]
                manifest[key + "_" + field] = expected
            else:
                assert manifest[key + "_" + field] == expected
    manifest.update(version=214, release_variant=release, purpose=title, candidate_parent=pinned_parent,
                    candidate_change=scope["changes"], kernel_source=str(kernel), kernel_sha256=digest(kernel),
                    hardware_validated=False, flash_performed=False, fastboot_boot_performed=False)
    changes = {kernel_member: kernel.read_bytes(), manifest_member: util["json_bytes"](manifest), menu_member: menu}
    return parent, old, firmware, signature, runtime, changes


def verify(path):
    source = read(root / "prepare/source-lock.json")
    assert source["parent_sha256"] == pinned_parent
    for relative, expected in source["files"].items():
        assert digest(root / relative) == expected, relative
    assert (root / "prepare/build.status").read_text().strip() == "0"
    parent, old, firmware, signature, runtime, changes = configuration()
    data, new_firmware, new_signature, image_sha = decode(path)
    assert old.keys() == data.keys() and (firmware, signature) == (new_firmware, new_signature)
    assert {name for name in old if data[name] != old[name]} == set(changes)
    assert all(data[name] == contents for name, contents in changes.items())
    config = tomllib.loads(data[menu_member].decode())
    man = json.loads(data[manifest_member])
    pack["MENU"]["verify_abi"]()
    chosen = pack["MENU"]["validate_menu"](config, man)
    assert config["boot"] == {"default": "xnu", "timeout": 2} and chosen[0]["argument_bytes"] == 1022
    assert man["release_variant"] == release and man["purpose"] == title and title.encode() in data[menu_member]
    assert {"pong_metal=1", "pong_gpu_scanout=1", "pong_adreno_start=1", "fb_hz=120"} <= set(man["boot_args"].split())
    assert not any(s.startswith(("pas4trial=", "pong_ui_software=", "pong_cpu_policy=")) for s in man["boot_args"].split())
    payload = data[kernel_member]
    for token in ("THOR CPU V211: governor=load", "THOR TARGET EXEC V210:", "THOR GLINK V209:",
                  "THOR MODEM LOAD V212: deferred before load-on", "thor-glink-ipcrtr", "IOAcceleratorES"):
        assert token.encode() in payload, token
    for token in read(root / "prepare/scope.json").get("kernel_new_strings", []):
        assert token.encode() in payload and token.encode() not in old[kernel_member], token
    for stage in (runtime["pool_path"] + "/PongMetalBridge.dylib", runtime["pool_path"] + "/libvulkan_freedreno.dylib",
                  runtime["diagnostic_stage_path"]):
        assert stage.encode() + bytes(1) in payload, stage
    scope = read(root / "prepare/scope.json")
    changed_names = {scope[key]["name"] for key in ("metal", "collector") if scope.get(key)}
    if scope.get("metal"):
        for name in ("PongMetalBridge.dylib", "libvulkan_freedreno.dylib"):
            assert (parent["pool_path"] + "/" + name).encode() + bytes(1) not in payload
    inventory = {}
    for name, parent_spec in parent["runtime"].items():
        source_dir = root.parent / "v151-balanced-rows/runtime" if name == "thor-apps-install" else root / "runtime"
        file = source_dir / name
        blob = file.read_bytes()
        spec = runtime["payloads"].get(name, parent_spec)
        assert sha(blob) == spec["sha256"] and len(blob) == spec["bytes"], name
        changed = name in changed_names
        assert (spec["sha256"] != parent_spec["sha256"]) == changed
        if changed:
            if name == "libpong-console-v205.dylib":
                assert parent["diagnostic_path"].encode() + bytes(1) not in payload
            assert old[kernel_member].count((base / "runtime" / name).read_bytes()) == 1
            assert (base / "runtime" / name).read_bytes() not in payload and blob not in old[kernel_member]
        assert payload.count(blob) == 1
        assert previous["loader"]["v"]["abi"](blob)["uuid"] == spec["uuid"], name
        subprocess.run(["codesign", "--verify", "--strict", str(file)], check=True)
        inventory[name] = dict(bytes=len(blob), offset=payload.index(blob), sha256=sha(blob), uuid=spec["uuid"])
    uuids = {subprocess.check_output(["xcrun", "dwarfdump", "--uuid", root / "kernel" / file], text=True).split()[1]
             for file in ("kernel-ipados18-thor.macho", "mach.development.pong", "mach.development.pong.unstripped")}
    assert len(uuids) == 1 and parent["kernel_uuid"] not in uuids
    _, off, size, _ = util["sections"](path)
    with tempfile.NamedTemporaryFile(dir=root, suffix=".fat") as tmp, path.open("rb") as image:
        image.seek(off)
        tmp.write(image.read(size))
        tmp.flush()
        subprocess.run(["/sbin/fsck_msdos", "-n", tmp.name], check=True, stdout=subprocess.DEVNULL)
    return dict(version=214, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=pinned_parent, parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=man["config_change"]["chosen_selectors"],
                boot_args=man["boot_args"], pool_path=runtime["pool_path"], diagnostic_path=runtime["diagnostic_stage_path"],
                runtime=inventory, firmware_sha256=firmware, signature_sha256=signature, filesystem_check=0,
                changed_fat_members=sorted(changes), source_lock_sha256=digest(root / "prepare/source-lock.json"),
                hardware_validated=False)


def build(tmp):
    _, old, _, _, _, changes = configuration()
    # The FAT seed predates v213. Copy the checked parent ADT into the newly built filesystem as well.
    changes[adt_member] = old[adt_member]
    assert digest(util["FULL"]) == util["PARENT_FULL_SHA"]
    full, compact = tmp / "full.img", tmp / "compact.img"
    shutil.copyfile(util["FULL"], full)
    epoch = 1795428802
    env = dict(os.environ, TZ="UTC", SOURCE_DATE_EPOCH=str(epoch))
    for index, (name, content) in enumerate(changes.items()):
        file = tmp / str(index)
        file.write_bytes(content)
        os.utime(file, (epoch, epoch))
        subprocess.run(["mcopy", "-m", "-o", "-i", util["volume"](full), file, "::" + name], check=True, env=env)
    util["compact"](full, compact)
    return compact


def main():
    assert __debug__
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("package", "verify", "replay"))
    action = parser.parse_args().action
    if action == "verify" or action == "package" and target.exists():
        result = verify(target)
        assert result == read(record)
    else:
        with tempfile.TemporaryDirectory(dir=root, prefix=".package-") as folder:
            tmp = Path(folder)
            candidate = build(tmp)
            result = verify(candidate)
            if action == "replay":
                assert result == read(record) and digest(candidate) == digest(target)
            else:
                receipt = tmp / "receipt"
                receipt.write_bytes(util["json_bytes"](result))
                os.link(candidate, target)
                os.replace(receipt, record)
    print(util["json_bytes"](result).decode(), end="")


if __name__ == "__main__":
    main()
