"""Transfer verified Thor cellular topology from Recovery FDT into the boot ADT."""

import argparse
from pathlib import Path
import runpy
import struct
import subprocess
import zlib

PROFILE = "thor-cellular-profile"
MAGIC = int.from_bytes(b"THCL", "little")

thor_out = Path(__file__).resolve().parents[1]
helpers = runpy.run_path(str(thor_out / "v152-amp-clusters/prepare-adt-v152.py"))
parse_adt, emit = helpers["parse_adt"], helpers["emit"]


def cellular_profile(tree):
    def get(node, prop, kind="x"):
        return subprocess.check_output(
            ["fdtget", "-t", kind, str(tree), node, prop], text=True
        ).strip()

    def cells(node, prop):
        return tuple(int(value, 16) for value in get(node, prop).split())

    def require(node, prop, expected):
        actual = cells(node, prop) if isinstance(expected, tuple) else get(node, prop, "s")
        if actual != expected:
            raise ValueError(f"{node}:{prop}: expected {expected!r}, got {actual!r}")
        return actual

    require("/", "model", "thor based on Qualcomm Technologies, Inc SM8475")
    if "qcom,cape" not in get("/", "compatible", "s").split():
        raise ValueError("Expected a Thor Cape FDT")

    reserved = "/reserved-memory"
    modem = "/soc/remoteproc-mss@04080000"
    smp2p = "/soc/qcom,smp2p-modem"
    ipcc = "/soc/qcom,ipcc@ed18000"
    ipa = "/soc/qcom,ipa@3e00000"
    glink = modem + "/glink-edge"
    ranges = (
        ("smem_region@80900000", (0, 0x80900000, 0, 0x200000)),
        ("ipa_fw_region@8b900000", (0, 0x8B900000, 0, 0x10000)),
        ("ipa_gsi_region@8b910000", (0, 0x8B910000, 0, 0xA000)),
        ("mpss_region@8bc00000", (0, 0x8BC00000, 0, 0x13200000)),
    )
    region_words = []
    for name, expected in ranges:
        node = f"{reserved}/{name}"
        _, start, _, size = require(node, "reg", expected)
        require(node, "no-map", ())
        region_words.extend((start, size))

    require(modem, "compatible", "qcom,cape-modem-pas")
    if get(modem, "status", "s") not in ("ok", "okay"):
        raise ValueError("Thor modem PAS is disabled in the source FDT")
    modem_base, modem_size = require(modem, "reg", (0x04080000, 0x10000))
    # Resolve phandles in this tree. Board dumps and live firmware may renumber them.
    mc = "/soc/interconnect@1"
    crypto = "/soc/interconnect@1700000"
    rsc = "/soc/rsc@17a00000"
    voter = rsc + "/bcm_voter"
    require(rsc, "compatible", "qcom,rpmh-rsc")
    require(rsc, "qcom,drv-id", (2,))
    require(rsc, "qcom,tcs-offset", (0xd00,))
    require(voter, "compatible", "qcom,bcm-voter")
    for node in (rsc, voter, mc, crypto):
        status = subprocess.check_output(
            ["fdtget", "-t", "s", "-d", "okay", str(tree), node, "status"], text=True
        ).strip()
        if status not in ("ok", "okay"):
            raise ValueError(f"{node}: interconnect provider or voter is disabled")
    hlos, = cells(voter, "phandle")
    mc_handle, = cells(mc, "phandle")
    crypto_handle, = cells(crypto, "phandle")
    handles = {hlos, mc_handle, crypto_handle}
    if len(handles) != 3 or handles.intersection((0, 0xffffffff)):
        raise ValueError("Invalid Thor modem interconnect or HLOS voter phandle")

    for provider, compatible in ((mc, "qcom,waipio-mc_virt"),
                                 (crypto, "qcom,waipio-aggre2_noc")):
        require(provider, "compatible", compatible)
        require(provider, "#interconnect-cells", (1,))
        names = get(provider, "qcom,bcm-voter-names", "s").split()
        voters = cells(provider, "qcom,bcm-voters")
        if (len(names) != len(voters) or names.count("hlos") != 1 or
                voters[names.index("hlos")] != hlos):
            raise ValueError(f"{provider}: HLOS voter does not resolve to the APSS RSC")

    names = get(modem, "interconnect-names", "s").split()
    endpoints = cells(modem, "interconnects")
    if sorted(names) != ["crypto_ddr", "rproc_ddr"] or len(endpoints) != 4 * len(names):
        raise ValueError("Unexpected Thor modem interconnect names or specifier length")
    expected = {"rproc_ddr": (mc_handle, 3, mc_handle, 512),
                "crypto_ddr": (crypto_handle, 43, mc_handle, 512)}
    for i, name in enumerate(names):
        if endpoints[4 * i:4 * i + 4] != expected[name]:
            raise ValueError(f"{modem}: {name} has unexpected interconnect endpoints")

    mpss_id, = cells(f"{reserved}/{ranges[3][0]}", "phandle")
    cma_id, = cells(f"{reserved}/linux,cma", "phandle")
    require(modem, "memory-region", (mpss_id, cma_id))
    require(glink, "transport", "smem")
    require(glink, "qcom,glink-label", "mpss")
    require(glink + "/qcom,modem_qrtr", "qcom,glink-channels", "IPCRTR")
    remote_pid, = require(glink, "qcom,remote-pid", (1,))
    require(smp2p, "qcom,local-pid", (0,))
    require(smp2p, "qcom,remote-pid", (remote_pid,))
    smp_tx, smp_rx = require(smp2p, "qcom,smem", (435, 428))
    ipcc_base, _ = require(ipcc, "reg", (0x0ED18000, 0x1000))
    require(glink, "mboxes", (*cells(ipcc, "phandle"), 2, 0))
    rmtfs = "/soc/qcom,rmtfs_sharedmem@0"
    require(rmtfs, "qcom,client-id", (1,))
    _, rmtfs_size = require(rmtfs, "reg", (0, 0x280000))

    require(ipa, "reg-names", "ipa-base gsi-base")
    ipa_base, _, gsi_base, _ = require(ipa, "reg", (0x03E00000, 0x84000, 0x03E04000, 0xFC000))
    ipa_offset, = require(ipa, "qcom,ipa-cfg-offset", (0x140000,))
    version_id, = require(ipa, "qcom,ipa-hw-ver", (0x16,))
    ipa_pas, = require(ipa, "pas-ids", (0x0F,))
    require(ipa, "firmware-names", "ipa_fws")
    gsi_mem_id, = cells(f"{reserved}/{ranges[2][0]}", "phandle")
    require(ipa, "memory-regions", (gsi_mem_id,))
    require(ipa, "interrupt-names", "ipa-irq gsi-irq")
    _, ipa_spi, _, _, gsi_spi, _ = require(ipa, "interrupts", (0, 654, 4, 0, 432, 4))
    ap_iommu, ap_sid, ap_flags = cells(ipa + "/ipa_smmu_ap", "iommus")
    uc_iommu, uc_sid, uc_flags = cells(ipa + "/ipa_smmu_uc", "iommus")
    if (ap_sid, uc_sid, ap_flags, uc_flags) != (0x5C0, 0x5C2, 0, 0) or (
        not ap_iommu or ap_iommu != uc_iommu
    ):
        raise ValueError("Unexpected Thor IPA SMMU configuration")

    words = (
        MAGIC, 1, zlib.crc32(tree.read_bytes()), len(ranges), *region_words,
        modem_base, modem_size, ipcc_base, ipa_base, ipa_base + ipa_offset, gsi_base,
        version_id, ipa_pas, ap_sid, uc_sid, remote_pid, smp_tx, smp_rx,
        rmtfs_size, ipa_spi, gsi_spi,
    )
    return struct.pack("<28I", *words)


def prepare(adt, profile):
    nodes = parse_adt(adt)
    if emit(nodes, "/") != adt:
        raise ValueError("Cannot reproduce original ADT")
    chosen = nodes["/chosen"]
    if PROFILE in chosen:
        raise ValueError(f"{PROFILE} already exists in ADT")
    chosen[PROFILE] = profile
    packed = emit(nodes, "/")
    if parse_adt(packed) != nodes:
        raise ValueError("Cellular profile ADT round-trip failed")
    return packed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adt", type=Path)
    parser.add_argument("thor_fdt", type=Path)
    args = parser.parse_args()
    profile = cellular_profile(args.thor_fdt)
    original = args.adt.read_bytes()
    packed = prepare(original, profile)
    args.adt.write_bytes(packed)
    print(f"Verified {PROFILE} ({len(profile)} bytes) from Thor Recovery FDT")
