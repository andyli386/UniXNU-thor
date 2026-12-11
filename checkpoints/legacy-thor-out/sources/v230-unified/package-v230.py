"""Package the v230 boot image from the v229 unified parent.

Four FAT members change: the prelinked kernel, its device tree (one new /chosen
selector, thor-bt-probe), the manifest and the menu title. Boot arguments,
firmware, signature and every embedded runtime library are byte-identical to v229.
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
base = root.parent / "v229-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
release = "v230-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v230 - Wi-Fi, BT probe, audio, power key"
added_selectors = {"thor-bt-probe": 2}
new_kernel_strings = (
    b"THOR BT V230: RUNNING mode=",
    b"THOR AUDIO V230: adsp_apps listener",
    b"thor-bt-probe",
)
# v228 and v229 changes must still be in the image.
carried_kernel_strings = (
    b"THOR CPU V228: governor=load ceiling=request-only",
    b"THOR PAS1 V228: rails=",
    b"THOR SERVE V228: final=",
    b"PongWifi: Thor mode=",
    b"THOR WLAN V229: PCIe0 probes skipped",
    b"THOR WLAN V229: firmware file=",
    b"THOR FB POWER V229: request=",
    b"thor-wifi",
    b"thor-panel-power",
)
changes = [
    "Bluetooth: Fold 2's QCA6490 probe is linked in. /chosen thor-bt-probe=2 clocks the SE20 UART, "
    "pulses BT_EN, sends HCI Reset and EDL_PATCH_GETVER/GET_BID and logs the ROM revision and board id. "
    "No radio. Mode 1 is a read-only inventory; mode 3 would download /chosen firmware blobs.",
    "Audio: the APSS/ADSP GLINK edge now also listens on adsp_apps (GPR: SPF, APM, PRM) with the stock "
    "20 x 512-byte intents and logs when the ADSP opens it and what it sends first. Diagnostic only: "
    "no graph, clock or DMA request is made. The worker keeps servicing the link between publishes.",
    "Carried from v229: QCA6490 Wi-Fi driver (thor-wifi=2), power-key panel off/on (thor-panel-power=1), "
    "PosterBoard in the UI injection list.",
    "Carried from v228: CPU governor without the false hardware ceiling and the input boost; ADSP rail "
    "vote; modem locator and read-only rmtfs with two read-only QMI queries.",
]
read = lambda path: json.loads(path.read_bytes())


def configuration():
    parent = read(base / "unified-verification.json")
    old, firmware, signature, parent_id = decode(base / parent["image"])
    assert parent_id == parent["image_sha256"] and parent["version"] == 229
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": {}})
    manifest = json.loads(old[manifest_member])
    assert args == parent["boot_args"] == manifest["boot_args"] and len(args.encode()) <= 1023
    assert "PosterBoard" in next(t for t in args.split() if t.startswith("pong_exec_inject="))
    assert not {"tmlow=1", "tmfull=1", "pong_gpu_prime=0"} & set(args.split())
    tree = api["parse_adt"](old[adt_member])
    for key in manifest["config_change"]["chosen_selectors"]:
        assert key in tree["/chosen"], key
    for key, level in added_selectors.items():
        assert key not in tree["/chosen"], key
        tree["/chosen"][key] = level.to_bytes(4, "little")
    dt = bytes(api["emit"](tree, "/"))
    assert api["parse_adt"](dt) == tree and dt != old[adt_member]
    selected = dict(manifest["config_change"]["chosen_selectors"]) | added_selectors
    manifest["adt_sha256"] = sha(dt)
    manifest["config_change"]["chosen_selectors"] = selected
    manifest["modem_trial"]["selected"] = selected
    assert (root / "runtime/final-inputs.json").read_bytes() == (base / "runtime/final-inputs.json").read_bytes()
    manifest.update(version=230, release_variant=release, purpose=title, candidate_parent=parent_id,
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
        assert payload.count(token) >= 1 and token not in old[kernel_member], token
        assert payload.count(token.replace(b"RUNNING mode=", b"RUNNING mode=2")) <= 1, token
    for token in carried_kernel_strings:
        assert payload.count(token) == 1 and old[kernel_member].count(token) == 1, token
    for needle in (b"_pong_wifi_start_optional", b"_pong_thor_wifi_firmware", b"_pong_wifi_irq_due",
                  b"thor_bt_probe"):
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
    return dict(version=230, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=parent["image_sha256"], parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=manifest["config_change"]["chosen_selectors"],
                added_selectors=added_selectors, boot_args=manifest["boot_args"],
                boot_argument_bytes=len(manifest["boot_args"].encode()), pool_path=parent["pool_path"],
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
