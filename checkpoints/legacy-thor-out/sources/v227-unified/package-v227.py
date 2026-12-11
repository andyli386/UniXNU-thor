"""Package and audit the single v227 boot image from its pinned v226 unified parent."""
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
base = root.parent / "v226-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
pinned_parent = "d2c138222f322ca29bc0c8a3e5754d37bad37a08983a023d4cb41ad0935bbd92"
release = "v227-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v227 - Display, cellular, Wi-Fi and battery"
selectors = ("thor-pas4-probe", "thor-glink-version", "thor-glink-ipcrtr", "thor-qrtr-rx-one", "thor-qrtr-ap-node", "thor-qrtr-rx-followup", "thor-qrtr-service-window", "thor-qrtr-ssctl-fields", "thor-qrtr-pd-state", "thor-adsp-pas1")


def read(path):
    return json.loads(path.read_bytes())


def configuration():
    parent = read(base / "unified-verification.json")
    assert read(base / "prepare/unified-replay.json") == parent
    old, firmware, signature, parent_id = decode(base / parent["image"])
    assert parent_id == pinned_parent == parent["image_sha256"]
    assert sha(old[kernel_member]) == parent["kernel_sha256"]
    runtime = read(root / "runtime/final-inputs.json")
    scope = read(root / "prepare/scope.json")
    # Keep the parent command line exactly, including the single demand-triggered reserve.
    replacements = scope.get("replace_args", {})
    assert not replacements
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": replacements})
    manifest = json.loads(old[manifest_member])
    assert manifest["version"] == 226 and manifest["release_variant"] == "v226-unified" and manifest["graphics_runtime_active"]
    baseline_args = parent["boot_args"]
    assert manifest["boot_args"] == baseline_args
    expected_args = baseline_args
    for old_value, new_value in replacements.items():
        assert baseline_args.split().count(old_value) == 1 and new_value not in baseline_args.split()
        expected_args = expected_args.replace(old_value, new_value)
    assert args == expected_args and len(args.encode()) == len(baseline_args.encode()) == 1022
    selected = dict.fromkeys(selectors, 1)
    tree = api["parse_adt"](old[adt_member])
    assert all(tree["/chosen"][key] == value.to_bytes(4, "little") for key, value in selected.items())
    assert sha(old[adt_member]) == parent["adt_sha256"]
    assert manifest["config_change"] == dict(bootargs_changed=False, thor_cpu_default=1, chosen_selectors=selected)
    assert manifest["modem_trial"]["selected"] == selected
    scope = read(root / "prepare/scope.json")
    assert scope["parent_sha256"] == pinned_parent and scope["release"] == release
    assert all(isinstance(k, str) and isinstance(v, int) and v == 1 for k, v in scope["added_selectors"].items())
    assert bytes(api["emit"](tree, "/")) == old[adt_member]
    assert set(scope["added_selectors"]).isdisjoint(tree["/chosen"])
    for key, value in scope["added_selectors"].items():
        tree["/chosen"][key] = value.to_bytes(4, "little")
    dt = bytes(api["emit"](tree, "/"))
    assert api["parse_adt"](dt) == tree and (dt != old[adt_member]) == bool(scope["added_selectors"])
    manifest["adt_sha256"] = sha(dt)
    manifest["config_change"]["chosen_selectors"] = selected | scope["added_selectors"]
    manifest["modem_trial"]["selected"] = selected | scope["added_selectors"]
    assert scope["changes"] and all(isinstance(s, str) and s for s in scope["changes"])
    metal = scope.get("metal")
    assert manifest["runtime_directory"] == parent["pool_path"]
    assert (runtime["pool_path"] != parent["pool_path"]) == bool(metal)
    manifest["runtime_directory"] = runtime["pool_path"]
    collector = scope.get("collector")
    assert manifest["diagnostic_stage_path"] == parent["diagnostic_path"]
    if collector:
        assert collector["stage_path"] == runtime["diagnostic_stage_path"] != parent["diagnostic_path"]
        manifest["diagnostic_stage_path"] = collector["stage_path"]
        manifest["diagnostic_delta"] = collector["purpose"]

    elif scope.get("collector_path"):
        assert runtime["diagnostic_stage_path"] == scope["collector_path"] != parent["diagnostic_path"]
        manifest["diagnostic_stage_path"] = scope["collector_path"]
        manifest["diagnostic_delta"] = "Stage the signed v220 diagnostics under the v227 path to identify each boot in both console histories."
    else:
        assert runtime["diagnostic_stage_path"] == parent["diagnostic_path"]
    if metal or collector:
        bridge_version = metal["source_release"] if metal else "v226"
        diagnostic_version = "v227" if collector else "v220"
        manifest["runtime_source"] = f"v227 signed Turnip, {bridge_version} signed Metal and {diagnostic_version} signed diagnostics"
    for key, name in (("bridge", "PongMetalBridge.dylib"), ("turnip", "libvulkan_freedreno.dylib"),
                      ("diagnostic", "libpong-console-v205.dylib")):
        for field in ("sha256", "uuid"):
            value = runtime["payloads"][name][field]
            assert manifest[key + "_" + field] == parent["runtime"][name][field]
            entry = {"bridge": metal, "turnip": scope.get("turnip"), "diagnostic": collector}[key]
            if entry:
                assert value == entry[field] != manifest[key + "_" + field]
                manifest[key + "_" + field] = value
            else:
                assert manifest[key + "_" + field] == value
    name = "libpong-settings-v185.dylib"
    settings = scope.get("settings")
    current = runtime["payloads"][name]
    assert manifest["ui_stage_tag"] == (base / "runtime/ui-tag.txt").read_text().strip() == (root / "runtime/ui-tag.txt").read_text().strip()
    assert manifest["ui_sha256"] == parent["runtime"]["libpong-ui.dylib"]["sha256"] == runtime["payloads"]["libpong-ui.dylib"]["sha256"]
    for field in ("sha256", "uuid"):
        assert manifest["settings_"+field] == parent["runtime"][name][field]
    if settings:
        assert current == {field: settings[field] for field in ("sha256", "bytes", "uuid")}
        assert current["sha256"] != parent["runtime"][name]["sha256"]
        assert settings["stage_path"] != manifest["settings_stage_path"]
        for field in ("sha256", "uuid", "stage_path"):
            manifest["settings_"+field]=settings[field]
    else:
        assert all(parent["runtime"][name][k]==v for k,v in current.items())
    manifest["config_change"]["bootargs_changed"] = bool(replacements)
    manifest.update(version=227, release_variant=release, purpose=title, candidate_parent=pinned_parent,
                    candidate_change=scope["changes"], kernel_source=str(kernel), kernel_sha256=digest(kernel),
                    boot_args=args, graphics_runtime_active=True, gpu_private_boot=False,
                    hardware_validated=False, flash_performed=False, fastboot_boot_performed=False)
    changes = {kernel_member: kernel.read_bytes(), manifest_member: util["json_bytes"](manifest), menu_member: menu}
    if dt != old[adt_member]:
        changes[adt_member] = dt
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
    assert config["boot"] == {"default": "xnu", "timeout": 2} and chosen[0]["argument_bytes"] == len(man["boot_args"].encode()) == 1022
    assert man["release_variant"] == release and man["purpose"] == title and title.encode() in data[menu_member]
    assert {"pong_metal=1", "pong_gpu_scanout=1", "pong_adreno_start=1", "fb_hz=120", "fb_copy=0", "pong_software_ui=1"} <= set(man["boot_args"].split())
    assert not any(s.startswith(("pas4trial=", "pong_ui_software=", "pong_cpu_policy=")) for s in man["boot_args"].split())
    payload = data[kernel_member]
    for token in ("THOR CPU V211: governor=load", "THOR TARGET EXEC V210:", "THOR GLINK V209:",
                  "THOR MODEM LOAD V212: deferred before load-on", "thor-glink-ipcrtr", "IOAcceleratorES",
                  "THOR SW V208: backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec"):
        assert token.encode() in payload, token
    previous_hardware_policy = b"THOR LAYERHOST V217: hardware backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec"
    assert previous_hardware_policy not in old[kernel_member] and previous_hardware_policy not in payload
    # Preserve the v226 radio, power and display observability in the actual packaged kernel.
    parent_scope = read(base / "prepare/scope.json")
    inherited_tokens = set(parent_scope["kernel_new_strings"]) - {parent["diagnostic_path"]}
    for token in sorted(inherited_tokens):
        assert token.encode() in old[kernel_member] and token.encode() in payload, token
    for token in read(root / "prepare/scope.json").get("kernel_new_strings", []):
        assert token.encode() in payload and token.encode() not in old[kernel_member], token
    for label, hexbytes in read(root / "prepare/scope.json").get("kernel_new_bytes", {}).items():
        pattern = bytes.fromhex(hexbytes)
        assert pattern in payload and pattern not in old[kernel_member], label
    for stage in (runtime["pool_path"] + "/PongMetalBridge.dylib", runtime["pool_path"] + "/libvulkan_freedreno.dylib",
                  runtime["diagnostic_stage_path"]):
        assert stage.encode() + bytes(1) in payload, stage
    assert man["graphics_runtime_active"] and not man["gpu_private_boot"]
    scope = read(root / "prepare/scope.json")
    if scope.get("collector_path"):
        assert parent["diagnostic_path"].encode() + bytes(1) not in payload
    changed_names = {scope[k]["name"] for k in ("metal", "turnip", "settings", "collector") if scope.get(k)}
    assert man["settings_stage_path"].encode() + bytes(1) in payload
    for field in ("sha256", "uuid"):
        assert man["settings_" + field] == runtime["payloads"]["libpong-settings-v185.dylib"][field]
    if scope.get("settings"):
        assert man["settings_stage_path"] == scope["settings"]["stage_path"]
        old_manifest = json.loads(old[manifest_member])
        assert (old_manifest["settings_stage_path"].encode() + bytes(1)) in old[kernel_member]
        assert (old_manifest["settings_stage_path"].encode() + bytes(1)) not in payload
        exec_source = (root / "build-tree/.cache/xnu-work/bsd/kern/kern_exec.c").read_text()
        for route in ('thor_stage_data_payload(p, "/private/var/pong", THOR_SETTINGS_V180_STAGE_PATH',
                      'static const char settings_library[] = THOR_SETTINGS_V180_STAGE_PATH;',
                      'static const char settings_process[] = "Preferences";',
                      '!strcmp(path, "/Applications/Preferences.app/Preferences")'):
            assert exec_source.count(route) == 1, route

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
        if name in changed_names:
            assert (base / "runtime" / name).read_bytes() in old[kernel_member]
            assert (base / "runtime" / name).read_bytes() not in payload
            assert spec["sha256"] != parent_spec["sha256"] and spec["uuid"] != parent_spec["uuid"]
            assert old[kernel_member].count(blob) == 0
        else:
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
    return dict(version=227, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=pinned_parent, parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=man["config_change"]["chosen_selectors"],
                boot_args=man["boot_args"], pool_path=runtime["pool_path"], diagnostic_path=runtime["diagnostic_stage_path"],
                runtime=inventory, firmware_sha256=firmware, signature_sha256=signature, filesystem_check=0,
                changed_fat_members=sorted(changes), source_lock_sha256=digest(root / "prepare/source-lock.json"),
                hardware_validated=False)


def build(tmp):
    _, old, _, _, _, changes = configuration()
    assert digest(util["FULL"]) == util["PARENT_FULL_SHA"]
    full, compact = tmp / "full.img", tmp / "compact.img"
    shutil.copyfile(util["FULL"], full)
    epoch = 1795428802
    env = dict(os.environ, TZ="UTC", SOURCE_DATE_EPOCH=str(epoch))
    # The reproducible full-size FAT base predates the v226 chosen properties.
    # Retain them even on releases whose only edits are in the kernel and manifest.
    members = {**changes, adt_member: changes.get(adt_member, old[adt_member])}
    for index, (name, content) in enumerate(members.items()):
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
