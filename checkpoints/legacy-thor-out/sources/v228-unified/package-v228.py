"""Package the v228 boot image from the verified v227 unified parent.

Only four FAT members change: the prelinked kernel, its device tree (one new
/chosen selector), the manifest and the menu title. Firmware, signature, boot
arguments and every embedded runtime library are byte-identical to v227.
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
base = root.parent / "v227-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
release = "v228-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v228 - CPU governor, battery, modem EFS"
enabled = (1).to_bytes(4, "little")
added_selectors = {"thor-rmtfs-serve": 1}
kernel_strings = (
    b"THOR CPU V228: governor=load ceiling=request-only",
    b"THOR CPU LIMIT V228: touch_us=",
    b"THOR PAS1 V228: rails=",
    b"THOR SERVE V228: qrtr hello sent=",
    b"THOR SERVE V228: final=",
    b"thor-rmtfs-serve",
)
changes = [
    "CPU: the EPSS DCVSH status bit is no longer read as a hardware ceiling. It is a latched interrupt and "
    "DOMAIN_STATE followed the request itself, which pinned the big and prime clusters to their lowest rows "
    "at 100% load in every touch window of v227.",
    "CPU: for 600 ms after the last touch a busy performance cluster is held at its top non-boost row and "
    "sampled every 8 ms; idle clusters still step down.",
    "Battery: ADSP rails are voted like upstream Pong and Fold 2 (one write of the highest legal LCX/LMX row); "
    "the scoped ARC read never completed and stopped PAS1 before INIT_IMAGE on every v227 boot.",
    "Cellular: the AP answers the modem's QRTR HELLO with a SERVREG locator and a read-only rmtfs service "
    "(QMI 14) on the QcomGlink transport, keeps the modem up while it initializes and sends two read-only "
    "queries (DMS operating mode, UIM card status). EFS writes stay in RAM.",
]
read = lambda path: json.loads(path.read_bytes())


def configuration():
    parent = read(base / "unified-verification.json")
    old, firmware, signature, parent_id = decode(base / parent["image"])
    assert parent_id == parent["image_sha256"] and parent["version"] == 227
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": {}})
    manifest = json.loads(old[manifest_member])
    assert args == parent["boot_args"] == manifest["boot_args"] and len(args.encode()) == 1022
    tree = api["parse_adt"](old[adt_member])
    for key in manifest["config_change"]["chosen_selectors"]:
        assert tree["/chosen"][key] == enabled, key
    for key in added_selectors:
        assert key not in tree["/chosen"], key
        tree["/chosen"][key] = enabled
    dt = bytes(api["emit"](tree, "/"))
    assert api["parse_adt"](dt) == tree and dt != old[adt_member]
    selected = dict(manifest["config_change"]["chosen_selectors"]) | added_selectors
    manifest["adt_sha256"] = sha(dt)
    manifest["config_change"]["chosen_selectors"] = selected
    manifest["modem_trial"]["selected"] = selected
    # The embedded runtime libraries are v227's, so their paths and hashes stay as they are.
    assert (root / "runtime/final-inputs.json").read_bytes() == (base / "runtime/final-inputs.json").read_bytes()
    manifest.update(version=228, release_variant=release, purpose=title, candidate_parent=parent_id,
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
    assert chosen[0]["argument_bytes"] == len(manifest["boot_args"].encode()) == 1022
    assert manifest["release_variant"] == release and title.encode() in data[menu_member]
    payload = data[kernel_member]
    for token in kernel_strings:
        assert payload.count(token) == 1 and token not in old[kernel_member], token
    for token in (b"THOR CPU LIMIT V227:", b"THOR PAS1 V226: rails="):
        assert token not in payload, token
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
    return dict(version=228, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=parent["image_sha256"], parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=manifest["config_change"]["chosen_selectors"],
                added_selectors=added_selectors, boot_args=manifest["boot_args"], pool_path=parent["pool_path"],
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
