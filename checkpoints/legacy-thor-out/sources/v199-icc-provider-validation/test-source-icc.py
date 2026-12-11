"""Replay the original profile and test the Thor ICC binding against DTB fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile


def set_prop(path, node, prop, kind, values):
    subprocess.run(["fdtput", "-t", kind, str(path), node, prop, *values.split()], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fdt", type=Path)
    parser.add_argument("adt", type=Path)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    loader = runpy.run_path(str(base / "prepare-cellular-adt-v156.py"))
    old = runpy.run_path(str(base.parent / "v156-switcher-cellular/prepare-cellular-adt-v156.py"))
    profile = loader["cellular_profile"]
    original = old["cellular_profile"](args.fdt)
    assert original == profile(args.fdt)
    shipped = loader["parse_adt"](args.adt.read_bytes())["/chosen"]["thor-cellular-profile"]
    assert len(original) == len(shipped) == 112
    words = lambda value: struct.unpack("<28I", value)
    diffs = [i for i, (a, b) in enumerate(zip(words(shipped), words(original))) if a != b]
    assert all(i == 2 for i in diffs)
    mc, crypto = "/soc/interconnect@1", "/soc/interconnect@1700000"
    rsc = "/soc/rsc@17a00000"
    modem = "/soc/remoteproc-mss@04080000"
    cases = {
        "rproc-target": [(modem, "interconnects", "x", "46 3 46 201 5a 2b 46 200")],
        "crypto-source": [(modem, "interconnects", "x", "46 3 46 200 46 2b 46 200")],
        "short-spec": [(modem, "interconnects", "x", "46 3 46 200")],
        "duplicate-path": [(modem, "interconnect-names", "s", "rproc_ddr rproc_ddr")],
        "display-voter": [(mc, "qcom,bcm-voters", "x", "a9 a9")],
        "voter-list-length": [(mc, "qcom,bcm-voters", "x", "a8")],
        "wrong-crypto-provider": [(crypto, "compatible", "s", "qcom,waipio-aggre1_noc")],
        "invalid-rsc": [(rsc, "qcom,drv-id", "x", "0")],
        "disabled-voter": [(rsc + "/bcm_voter", "status", "s", "disabled")],
        "renumber-and-reorder": [
            (mc, "phandle", "x", "1550"), (crypto, "phandle", "x", "1551"),
            (rsc + "/bcm_voter", "phandle", "x", "1552"),
            (mc, "qcom,bcm-voter-names", "s", "disp hlos"),
            (mc, "qcom,bcm-voters", "x", "a9 1552"), (crypto, "qcom,bcm-voters", "x", "1552"),
            (modem, "interconnect-names", "s", "crypto_ddr rproc_ddr"),
            (modem, "interconnects", "x", "1551 2b 1550 200 1550 3 1550 200")],
    }
    outcomes = {}
    with tempfile.TemporaryDirectory() as directory:
        for name, edits in cases.items():
            fixture = Path(directory) / "thor.dtb"
            shutil.copyfile(args.fdt, fixture)
            for node, prop, kind, values in edits:
                set_prop(fixture, node, prop, kind, values)
            try:
                modified = profile(fixture)
            except ValueError as err:
                assert name != "renumber-and-reorder", err
                outcomes[name] = "rejected"
            else:
                assert name == "renumber-and-reorder", name
                assert modified == old["cellular_profile"](fixture)
                outcomes[name] = "accepted"
    print(json.dumps({"cases": outcomes, "vendor_old_new_identical": True,
                      "vendor_crc32": hex(words(original)[2]), "image_source_crc32": hex(words(shipped)[2]),
                      "profile_words_differing": diffs, "image_adt_sha256": hashlib.sha256(args.adt.read_bytes()).hexdigest(),
                      "image_profile_sha256": hashlib.sha256(shipped).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
