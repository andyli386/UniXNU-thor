"""Package the v231 boot image from the v230 unified parent.

Two things change against v230, both fixes for the boot panic of 2026-11-25:

1. Kernel: bsd/kern/qsort.c keeps the swap scratch out of the recursive frame
   (swapfunc is a non-inlined, unvectorised leaf).  qsort's frame drops from
   0x600 to 0x90 bytes, so the ten-level recursion reached while sorting the
   kalloc-type views no longer runs off the 16 KiB boot stack.
2. Boot arguments: `tmlow=1 tmfull=1` are back.  They are read by the flashed
   firmware's loader (ThorDarwinBoot.c), not by the kernel: they hand XNU the
   private high RAM banks and the low bank that carries the native scanout lease
   and the modem DMA tail.  v229 dropped them as "unread"; every working boot
   before that had them.

Three FAT members change: the prelinked kernel, the manifest and the menu (title
and command line).  The device tree, firmware, signature and every embedded
runtime library are byte-identical to v230.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import tomllib

root = Path(__file__).resolve().parent
base = root.parent / "v230-unified"
previous = runpy.run_path(str(root.parent / "v212-integrated/package-v212.py"))
decode, util, pack, sha, digest, kernel_member, manifest_member, menu_member, api = (
    previous[n] for n in ("decode", "util", "pack", "sha", "filehash", "k", "m", "c", "api")
)
adt_member = kernel_member + ".adt"
release = "v231-unified"
target = root / ("boot-thor-unixnu-" + release + ".img")
record = root / "unified-verification.json"
kernel = root / "kernel/kernel-ipados18-thor.macho"
title = "Thor v231 - boot stack fix, full RAM"
# v227 order: fb_filter=0 tmlow=1 memlog=1 [pong_gpu_prime=0] tmfull=1 pong_exec_inject=...
restored = {"memlog=1": "tmlow=1 memlog=1 tmfull=1"}
changes = [
    "Boot panic fixed: qsort() is called on the 16 KiB boot stack at startup and recursed ten levels deep while "
    "sorting the kalloc-type views (v229's Wi-Fi driver added six views, which took the depth from 8 to 10). "
    "Each level cost 0x600 bytes because the vectorised swap was inlined, so 0x3ff0 of the 0x4000-byte stack "
    "was used and the comparator's frame landed in the guard page: 'Invalid kernel stack pointer' right after "
    "'VM bootstrap done'. swapfunc is now a separate unvectorised leaf; the sort needs 0xa10 of the 0x4000-byte "
    "stack at depth 10 (was 0x4010).",
    "Boot arguments: tmlow=1 and tmfull=1 restored. They are options of the flashed firmware's loader and hand "
    "XNU the private high RAM banks (9214 MiB in three banks; every working boot accepts 9997 MiB) and the low "
    "bank that carries the native scanout lease and the modem DMA tail. Without them v230 came up with a "
    "different, smaller memory map (its panic screen reads 1662854 free pages where earlier boots print 2490641).",
    "Carried from v230 unchanged: QCA6490 Wi-Fi driver (thor-wifi=2), Bluetooth probe (thor-bt-probe=2), "
    "adsp_apps listener, power-key panel off/on (thor-panel-power=1), PosterBoard in the UI injection list.",
    "Carried from v228: CPU governor without the false hardware ceiling and the input boost; ADSP rail vote; "
    "modem locator and read-only rmtfs with two read-only QMI queries.",
]
# v228, v229 and v230 changes must still be in the image.
carried_kernel_strings = (
    b"THOR BT V230: RUNNING mode=",
    b"THOR AUDIO V230: adsp_apps listener",
    b"THOR CPU V228: governor=load ceiling=request-only",
    b"THOR PAS1 V228: rails=",
    b"THOR SERVE V228: final=",
    b"PongWifi: Thor mode=",
    b"THOR WLAN V229: PCIe0 probes skipped",
    b"THOR WLAN V229: firmware file=",
    b"THOR FB POWER V229: request=",
    b"thor-bt-probe",
    b"thor-wifi",
    b"thor-panel-power",
)
BOOT_STACK = 0x4000      # INTSTACK_SIZE (4*4096): the stack arm_init() and kernel_bootstrap() run on
read = lambda path: json.loads(path.read_bytes())


def segments(data):
    ncmds = struct.unpack_from("<I", data, 16)[0]
    out, off = [], 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == 0x19:
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            out.append((vmaddr, filesize, fileoff))
        off += size
    return out


def bytes_at(data, vmaddr, count):
    for va, filesize, fileoff in segments(data):
        if va <= vmaddr and vmaddr + count <= va + filesize:
            return data[fileoff + vmaddr - va:fileoff + vmaddr - va + count]
    raise ValueError("0x%x is not file-backed" % vmaddr)


def symbol_address(path, name):
    out = subprocess.check_output(["xcrun", "nm", "-arch", "arm64", str(path)], text=True)
    hits = [int(l.split()[0], 16) for l in out.splitlines() if l.split()[-1:] == [name]]
    assert len(hits) == 1, (name, hits)
    return hits[0]


def prologue_frame(code):
    """Stack bytes a function's prologue reserves: pre-indexed 64-bit stp on sp plus sub sp, sp, #imm."""
    total = 0
    for (w,) in struct.iter_unpack("<I", code):
        if w & 0xFFE003E0 == 0xA9A003E0:            # stp xt, xt2, [sp, #imm7]!  (pre-index, 64-bit)
            imm7 = (w >> 15) & 0x7F
            total += (0x80 - imm7 if imm7 & 0x40 else -imm7) * 8
        elif w & 0xFF8003FF == 0xD10003FF:          # sub sp, sp, #imm{, lsl #12}
            imm12, shift = (w >> 10) & 0xFFF, (w >> 22) & 1
            total += imm12 << (12 if shift else 0)
        elif w & 0xFFFFFC1F == 0xD50323BF:          # mov sp, ...
            break
        if w == 0xD65F03C0:                         # ret
            break
    return total


def configuration():
    parent = read(base / "unified-verification.json")
    old, fw, sig, id_ = decode(base / parent["image"])
    assert parent_id_ok(parent, id_) and parent["version"] == 230
    menu, args = pack["new_menu"](old[menu_member], {"title": title, "replace_args": restored})
    manifest = json.loads(old[manifest_member])
    assert old[menu_member].count(b"tmlow=1") == 0 and old[menu_member].count(b"tmfull=1") == 0
    assert "tmlow=1" not in parent["boot_args"] and "tmfull=1" not in parent["boot_args"]
    assert args.replace("tmlow=1 ", "").replace("tmfull=1 ", "") == parent["boot_args"] == manifest["boot_args"]
    assert "PosterBoard" in next(t for t in args.split() if t.startswith("pong_exec_inject="))
    assert "pong_gpu_prime=0" not in args.split()          # only the upstream PongMetal driver reads it
    assert len(args.encode()) <= 1023
    tree = api["parse_adt"](old[adt_member])
    for key, level in manifest["config_change"]["chosen_selectors"].items():
        assert tree["/chosen"][key] == level.to_bytes(4, "little"), key
    assert bytes(api["emit"](tree, "/")) == old[adt_member]   # the device tree is unchanged
    dt = old[adt_member]
    assert (root / "runtime/final-inputs.json").read_bytes() == (base / "runtime/final-inputs.json").read_bytes()
    old_qsort = prologue_frame(bytes_at(old[kernel_member], symbol_address(base / "kernel/kernel-ipados18-thor.macho", "_qsort"), 64))
    new_qsort = prologue_frame(bytes_at(kernel.read_bytes(), symbol_address(kernel, "_qsort"), 64))
    assert old_qsort == 0x600 and new_qsort <= 0x100, (old_qsort, new_qsort)
    manifest.update(version=231, release_variant=release, purpose=title, candidate_parent=id_,
                    candidate_change=changes, kernel_source=str(kernel), kernel_sha256=digest(kernel),
                    boot_args=args, graphics_runtime_active=True, gpu_private_boot=False,
                    hardware_validated=False, flash_performed=False, fastboot_boot_performed=False,
                    kernel_change="qsort: swapfunc out of line and unvectorised (boot stack overflow)")
    manifest["config_change"] = dict(manifest["config_change"], bootargs_changed=True,
                                     restored_boot_args=["tmlow=1", "tmfull=1"])
    # The FAT template still carries an older device tree, so v230's tree is written back unchanged.
    members = {kernel_member: kernel.read_bytes(), adt_member: dt,
               manifest_member: util["json_bytes"](manifest), menu_member: menu}
    changed = {kernel_member, manifest_member, menu_member}
    return parent, old, fw, sig, members, new_qsort, changed


def parent_id_ok(parent, id_):
    return id_ == parent["image_sha256"]


def verify(path):
    assert (root / "prepare/build.status").read_text().strip() == "0"
    parent, old, firmware, signature, members, qsort_frame, changed = configuration()
    data, new_firmware, new_signature, image_sha = decode(path)
    assert old.keys() == data.keys() and (firmware, signature) == (new_firmware, new_signature)
    assert {name for name in old if old[name] != data[name]} == changed
    assert all(data[name] == content for name, content in members.items())
    config = tomllib.loads(data[menu_member].decode())
    manifest = json.loads(data[manifest_member])
    pack["MENU"]["verify_abi"]()
    chosen = pack["MENU"]["validate_menu"](config, manifest)
    assert config["boot"] == {"default": "xnu", "timeout": 2}
    assert chosen[0]["argument_bytes"] == len(manifest["boot_args"].encode()) <= 1023
    assert manifest["release_variant"] == release and title.encode() in data[menu_member]
    payload = data[kernel_member]
    # The small-frame qsort is what is in the image, not only in the build tree.
    assert prologue_frame(bytes_at(payload, symbol_address(kernel, "_qsort"), 64)) == qsort_frame
    assert prologue_frame(bytes_at(old[kernel_member], symbol_address(kernel, "_qsort"), 64)) == 0x600
    for token in carried_kernel_strings:
        assert payload.count(token) == 1 and old[kernel_member].count(token) == 1, token
    for needle in (b"_pong_wifi_start_optional", b"_pong_thor_wifi_firmware", b"_pong_wifi_irq_due", b"thor_bt_probe"):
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
    return dict(version=231, variant="unified", embedded_release_id=release, image=target.name,
                image_bytes=path.stat().st_size, image_sha256=image_sha, kernel_uuid=uuids.pop(),
                kernel_sha256=sha(payload), parent_sha256=parent["image_sha256"], parent_kernel_uuid=parent["kernel_uuid"],
                adt_sha256=sha(data[adt_member]), chosen_selectors=manifest["config_change"]["chosen_selectors"],
                restored_boot_args=manifest["config_change"]["restored_boot_args"], boot_args=manifest["boot_args"],
                boot_argument_bytes=len(manifest["boot_args"].encode()), qsort_frame_bytes=qsort_frame,
                boot_stack_bytes=BOOT_STACK, pool_path=parent["pool_path"],
                diagnostic_path=parent["diagnostic_path"], runtime=parent["runtime"],
                firmware_sha256=firmware, signature_sha256=signature, filesystem_check=0,
                changed_fat_members=sorted(changed), candidate_change=changes, hardware_validated=False)


def build(tmp):
    _, old, _, _, members, _, _ = configuration()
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
