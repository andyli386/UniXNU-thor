"""Package the v229 boot image from the v228 unified parent.

Four FAT members change: the prelinked kernel, its device tree (two new /chosen
selectors), the manifest and the menu (title and boot arguments). The boot
arguments drop three that no code reads and append PosterBoard to the UI
injection list, which is the wallpaper fix. Firmware, signature and every
embedded runtime library are byte-identical to v228.
"""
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
base = root.parent / "v228-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
release = "v229-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v229 - Wi-Fi, panel power, wallpaper"
enabled = (1).to_bytes(4, "little")
added_selectors = {"thor-wifi": 2, "thor-panel-power": 1}
removed_args = ["tmlow=1", "tmfull=1", "pong_gpu_prime=0"]   # no reader in kernel, drivers or shims
injected = "PosterBoard"
new_kernel_strings = (
    b"PongWifi: Thor mode=",
    b"PongWifi: QCA6490 PCIe link established",
    b"THOR WLAN V229: PCIe0 probes skipped",
    b"THOR WLAN V229: firmware file=",
    b"THOR FB POWER V229: request=",
    b"thor-wifi",
    b"thor-panel-power",
)
# v228's own changes must still be in the image.
carried_kernel_strings = (
    b"THOR CPU V228: governor=load ceiling=request-only",
    b"THOR PAS1 V228: rails=",
    b"THOR SERVE V228: final=",
)
changes = [
    "Wi-Fi: the QCA6490 driver (Linux 7.0.14 ath11k and MHI on the zizhan driver tree) is linked in and "
    "starts from /chosen thor-wifi=2. Thor's own board profile: live-DT PHY table, six WLAN rails, "
    "100 MHz refgen row 10. Firmware is read at run time from the phone's modem partition "
    "(image/qca6490); nothing is embedded. thor-wifi=1 trains the link, logs the endpoint and stops.",
    "Power key: selector 12 now blanks the panel (DCS display off/on over the DSI command DMA path) "
    "under /chosen thor-panel-power=1. The first request only records which argument means on.",
    "Wallpaper: PosterBoard is added to the UI injection list, so the storage adaptation the shim "
    "carries runs and the stock file-protection calls stop failing on plain APFS.",
    "Carried from v228: CPU governor without the false hardware ceiling and the input boost; ADSP rail "
    "vote; modem locator and read-only rmtfs with two read-only QMI queries.",
]
read = lambda path: json.loads(path.read_bytes())


def configuration():
    parent = read(base / "unified-verification.json")
    old, firmware, signature, parent_id = decode(base / parent["image"])
    assert parent_id == parent["image_sha256"] and parent["version"] == 228
    inject = next(token for token in parent["boot_args"].split() if token.startswith("pong_exec_inject="))
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": {inject: inject + "," + injected},
                                                    "remove_args": removed_args})
    manifest = json.loads(old[manifest_member])
    assert args != parent["boot_args"] == manifest["boot_args"] and len(args.encode()) <= 1023
    assert (inject + "," + injected) in args.split() and not set(removed_args) & set(args.split())
    tree = api["parse_adt"](old[adt_member])
    for key in manifest["config_change"]["chosen_selectors"]:
        assert tree["/chosen"][key] == enabled, key
    for key, level in added_selectors.items():
        assert key not in tree["/chosen"], key
        tree["/chosen"][key] = level.to_bytes(4, "little")
    dt = bytes(api["emit"](tree, "/"))
    assert api["parse_adt"](dt) == tree and dt != old[adt_member]
    selected = dict(manifest["config_change"]["chosen_selectors"]) | added_selectors
    manifest["adt_sha256"] = sha(dt)
    manifest["config_change"]["chosen_selectors"] = selected
    manifest["modem_trial"]["selected"] = selected
    # The embedded runtime libraries are v227's, so their paths and hashes stay as they are.
    assert (root / "runtime/final-inputs.json").read_bytes() == (base / "runtime/final-inputs.json").read_bytes()
    manifest.update(version=229, release_variant=release, purpose=title, candidate_parent=parent_id,
                    candidate_change=changes, kernel_source=str(kernel), kernel_sha256=digest(kernel),
                    boot_args=args, graphics_runtime_active=True, gpu_private_boot=False,
                    hardware_validated=False, flash_performed=False, fastboot_boot_performed=False)
    members = {kernel_member: kernel.read_bytes(), adt_member: dt,
               manifest_member: util["json_bytes"](manifest), menu_member: menu}
    return parent, old, firmware, signature, members


def verify(path):
    assert (root / "prepare/build.status").read_text().strip() == "0"
    parent, old, firmware, signature, members = configuration()
    data, new_firmware, new_signature, image_sha = decode(path)
    assert old.keys() == data.keys() and (firmware, signature) == (new_firmware, new_signature)
    assert {name for name in old if old[name] != data[name]} == set(members)
    assert all(data[name] == content for name, content in members.items())
    config = tomllib.loads(data[menu_member].decode())
    manifest = json.loads(data[manifest_member])
    pack["MENU"]["verify_abi"]()
    chosen = pack["MENU"]["validate_menu"](config, manifest)
    assert config["boot"] == {"default": "xnu", "timeout": 2}
    assert chosen[0]["argument_bytes"] == len(manifest["boot_args"].encode()) <= 1023
    assert manifest["release_variant"] == release and title.encode() in data[menu_member]
    payload = data[kernel_member]
    for token in new_kernel_strings:
        assert payload.count(token) == 1 and token not in old[kernel_member], token
    for token in carried_kernel_strings:
        assert payload.count(token) == 1 and old[kernel_member].count(token) == 1, token
    for token in (b"THOR CPU LIMIT V227:", b"PongWifi: firmware %s bytes=%u\n"):
        assert token not in payload, token
    for needle in (b"_pong_wifi_start_optional", b"_pong_thor_wifi_firmware", b"_pong_wifi_irq_due"):
        assert needle in payload, needle
    # Every embedded library of the parent is still present exactly once.
    for name, spec in parent["runtime"].items():
        folder = root.parent / "v151-balanced-rows/runtime" if name == "thor-apps-install" else root / "runtime"
        blob = (folder / name).read_bytes()
        assert sha(blob) == spec["sha256"] and len(blob) == spec["bytes"] and payload.count(blob) == 1, name
    uuids = {subprocess.check_output(["xcrun", "dwarfdump", "--uuid", str(root / "kernel" / f)], text=True).split()[1]
             for f in ("kernel-ipados18-thor.macho", "mach.development.pong", "mach.development.pong.unstripped")}
    assert len(uuids) == 1 and uuids != {parent["kernel_uuid"]}
    _, offset, size, _ = util["sections"](path)
    with tempfile.NamedTemporaryFile(dir=root, suffix=".fat") as tmp, path.open("rb") as image:
        image.seek(offset)
        tmp.write(image.read(size))
        tmp.flush()
        subprocess.run(["/sbin/fsck_msdos", "-n", tmp.name], check=True, stdout=subprocess.DEVNULL)
    return dict(version=229, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=parent["image_sha256"], parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=manifest["config_change"]["chosen_selectors"],
                added_selectors=added_selectors, removed_boot_args=removed_args, injected_processes=[injected],
                boot_args=manifest["boot_args"], boot_argument_bytes=len(manifest["boot_args"].encode()), pool_path=parent["pool_path"],
                diagnostic_path=parent["diagnostic_path"], runtime=parent["runtime"],
                firmware_sha256=firmware, signature_sha256=signature, filesystem_check=0,
                changed_fat_members=sorted(members), candidate_change=changes, hardware_validated=False)


def build(tmp):
    _, old, _, _, members = configuration()
    assert digest(util["FULL"]) == util["PARENT_FULL_SHA"]
    full, compact = tmp / "full.img", tmp / "compact.img"
    shutil.copyfile(util["FULL"], full)
    epoch = 1795428802
    env = dict(os.environ, TZ="UTC", SOURCE_DATE_EPOCH=str(epoch))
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
    parser.add_argument("action", choices=("package", "verify"))
    action = parser.parse_args().action
    if action == "verify" or action == "package" and target.exists():
        result = verify(target)
    else:
        with tempfile.TemporaryDirectory(dir=root, prefix=".package-") as folder:
            tmp = Path(folder)
            candidate = build(tmp)
            result = verify(candidate)
            (tmp / "receipt").write_bytes(util["json_bytes"](result))
            os.link(candidate, target)
            os.replace(tmp / "receipt", record)
    if action == "verify":
        assert result == read(record), "image differs from its receipt"
    print(util["json_bytes"](result).decode(), end="")


if __name__ == "__main__":
    main()
