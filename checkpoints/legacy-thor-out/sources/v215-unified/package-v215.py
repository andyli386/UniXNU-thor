"""Package and audit the single v215 boot image from its pinned v214 unified parent."""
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
base = root.parent / "v214-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
pinned_parent = "354e5792e2bbf5e4fe412e0943ea0875cf4bf72a1d9653ef5892e01dc6ff7c5f"
release = "v215-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v215 - Software display and cellular"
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
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": {},
        "remove_args": ["pong_metal=1", "pong_gpu_scanout=1"], "append_args": ["pong_ui_software=1"]})
    manifest = json.loads(old[manifest_member])
    assert manifest["version"] == 214 and manifest["release_variant"] == "v214-unified" and manifest["graphics_runtime_active"]
    assert manifest["boot_args"] == parent["boot_args"]
    old_args = parent["boot_args"].split()
    assert args.split() == [word for word in old_args if word not in {"pong_metal=1", "pong_gpu_scanout=1"}] + ["pong_ui_software=1"]
    selected = dict.fromkeys(selectors, 1)
    tree = api["parse_adt"](old[adt_member])
    assert all(tree["/chosen"][key] == value.to_bytes(4, "little") for key, value in selected.items())
    assert sha(old[adt_member]) == parent["adt_sha256"]
    assert manifest["config_change"] == dict(bootargs_changed=False, thor_cpu_default=1, chosen_selectors=selected)
    assert manifest["modem_trial"]["selected"] == selected
    scope = read(root / "prepare/scope.json")
    assert scope["parent_sha256"] == pinned_parent and scope["release"] == release
    assert scope["changes"] and all(isinstance(s, str) and s for s in scope["changes"])
    assert manifest["runtime_directory"] == runtime["pool_path"] == parent["pool_path"]
    assert manifest["diagnostic_stage_path"] == runtime["diagnostic_stage_path"] == parent["diagnostic_path"]
    for key, name in (("bridge", "PongMetalBridge.dylib"), ("turnip", "libvulkan_freedreno.dylib"),
                      ("diagnostic", "libpong-console-v205.dylib")):
        for field in ("sha256", "uuid"):
            assert manifest[key + "_" + field] == runtime["payloads"][name][field]
    manifest["config_change"]["bootargs_changed"] = True
    manifest.update(version=215, release_variant=release, purpose=title, candidate_parent=pinned_parent,
                    candidate_change=scope["changes"], kernel_source=str(kernel), kernel_sha256=digest(kernel),
                    boot_args=args, graphics_runtime_active=False, gpu_private_boot=True,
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
    assert config["boot"] == {"default": "xnu", "timeout": 2} and chosen[0]["argument_bytes"] == len(man["boot_args"].encode()) == 1009
    assert man["release_variant"] == release and man["purpose"] == title and title.encode() in data[menu_member]
    assert {"pong_ui_software=1", "pong_adreno_start=1", "fb_hz=120", "fb_copy=0", "pong_software_ui=1"} <= set(man["boot_args"].split())
    assert not any(s.startswith(("pas4trial=", "pong_metal=", "pong_gpu_scanout=", "pong_cpu_policy=")) for s in man["boot_args"].split())
    payload = data[kernel_member]
    for token in ("THOR CPU V211: governor=load", "THOR TARGET EXEC V210:", "THOR GLINK V209:",
                  "THOR MODEM LOAD V212: deferred before load-on", "thor-glink-ipcrtr", "IOAcceleratorES"):
        assert token.encode() in payload, token
    for token in read(root / "prepare/scope.json").get("kernel_new_strings", []):
        assert token.encode() in payload and token.encode() not in old[kernel_member], token
    for stage in (runtime["pool_path"] + "/PongMetalBridge.dylib", runtime["pool_path"] + "/libvulkan_freedreno.dylib",
                  runtime["diagnostic_stage_path"]):
        assert stage.encode() + bytes(1) in payload, stage
    assert not man["graphics_runtime_active"] and man["gpu_private_boot"]
    inventory = {}
    for name, parent_spec in parent["runtime"].items():
        source_dir = root.parent / "v151-balanced-rows/runtime" if name == "thor-apps-install" else root / "runtime"
        file = source_dir / name
        blob = file.read_bytes()
        spec = runtime["payloads"].get(name, parent_spec)
        assert sha(blob) == spec["sha256"] and len(blob) == spec["bytes"], name
        assert spec["sha256"] == parent_spec["sha256"] and spec["uuid"] == parent_spec["uuid"]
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
    return dict(version=215, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=pinned_parent, parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=man["config_change"]["chosen_selectors"],
                boot_args=man["boot_args"], pool_path=runtime["pool_path"], diagnostic_path=runtime["diagnostic_stage_path"],
                runtime=inventory, firmware_sha256=firmware, signature_sha256=signature, filesystem_check=0,
                changed_fat_members=sorted(changes), source_lock_sha256=digest(root / "prepare/source-lock.json"),
                hardware_validated=False)


def build(tmp):
    _, old, _, _, _, changes = configuration()
    # The FAT seed predates v214. Copy the checked parent ADT into the newly built filesystem as well.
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
