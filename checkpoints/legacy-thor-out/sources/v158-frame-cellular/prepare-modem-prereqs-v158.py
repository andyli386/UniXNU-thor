"""Record verified Thor Recovery FDT modem prerequisites in the boot ADT."""

import argparse
from pathlib import Path
import runpy
import struct
import subprocess

PROFILE = "thor-modem-prereqs"
MAGIC = int.from_bytes(b"THM8", "little")

# Xiaomi MiCode mayfly-s-oss, drivers/remoteproc/qcom_q6v5_pas.c:
# qcom,cape-modem-pas selects cape_mpss_resource (PAS 4, modem.mdt).
# This descriptor describes the downstream driver, with no runtime status.
MSS_DESCRIPTOR_PAS = 4


def modem_prereqs(tree, topology):
    def get(node, prop, kind="x"):
        return subprocess.check_output(
            ["fdtget", "-t", kind, str(tree), node, prop], text=True
        ).strip()

    def require(node, prop, expected):
        if isinstance(expected, tuple):
            actual = tuple(int(value, 16) for value in get(node, prop).split())
        else:
            actual = get(node, prop, "s")
        if actual != expected:
            raise ValueError(f"{node}:{prop}: expected {expected!r}, got {actual!r}")
        return actual

    def phandle(node):
        handle, = (int(value, 16) for value in get(node, "phandle").split())
        if not 0 < handle < 0xFFFFFFFF:
            raise ValueError(f"{node}: invalid phandle {handle:#x}")
        return handle

    def properties(node):
        return subprocess.check_output(["fdtget", "-p", str(tree), node], text=True).split()

    modem = "/soc/remoteproc-mss@04080000"
    cma = "/reserved-memory/linux,cma"
    glink = modem + "/glink-edge"
    qrtr = glink + "/qcom,modem_qrtr"
    smp2p = "/soc/qcom,smp2p-modem"
    smp_out = smp2p + "/master-kernel"
    smp_in = smp2p + "/slave-kernel"
    ipcc = "/soc/qcom,ipcc@ed18000"
    gic = "/soc/interrupt-controller@17100000"
    rsc = "/soc/rsc@17a00000"
    xo = rsc + "/qcom,rpmhclk"
    cx = rsc + "/rpmh-regulator-cxlvl/regulator-pm8350c-s6-level"
    mx = rsc + "/rpmh-regulator-msslvl/regulator-pm8350c-s4-level"
    qmp = "/soc/power-controller@c300000"
    mc_virt = "/soc/interconnect@1"
    aggre2 = "/soc/interconnect@1700000"
    smem = "/soc/qcom,smem"
    smem_mem = "/reserved-memory/smem_region@80900000"
    rmtfs = "/soc/qcom,rmtfs_sharedmem@0"
    # Vendor drivers define the expected signaling routes. FDT flags are
    # interpreted using each node's declared number of argument cells.
    gic_id = phandle(gic)
    ipcc_id = phandle(ipcc)
    inbound_id = phandle(smp_in)
    outbound_id = phandle(smp_out)
    require(gic, "compatible", "arm,gic-v3")
    require(gic, "#interrupt-cells", (3,))
    require(smp2p, "compatible", "qcom,smp2p")
    require(smp_in, "qcom,entry-name", "slave-kernel")
    require(smp_in, "interrupt-controller", ())
    require(smp_in, "#interrupt-cells", (2,))
    require(smp_out, "qcom,entry-name", "master-kernel")
    require(smp_out, "#qcom,smem-state-cells", (1,))
    require(modem, "interrupt-names", "wdog fatal handover ready stop-ack shutdown-ack")
    watchdog_spi = 264
    fatal, handover, ready, stop_ack, shutdown_ack = 0, 2, 1, 3, 7
    require(
        modem,
        "interrupts-extended",
        (gic_id, 0, watchdog_spi, 1, inbound_id, fatal, 0, inbound_id,
         handover, 0, inbound_id, ready, 0, inbound_id, stop_ack, 0,
         inbound_id, shutdown_ack, 0),
    )
    stop = 0
    require(modem, "qcom,smem-state-names", "stop")
    require(modem, "qcom,smem-states", (outbound_id, stop))

    require(ipcc, "compatible", "qcom,ipcc")
    require(ipcc, "#interrupt-cells", (3,))
    require(ipcc, "#mbox-cells", (2,))
    ipcc_irq_parent = ipcc if "interrupt-parent" in properties(ipcc) else "/soc"
    require(ipcc_irq_parent, "interrupt-parent", (gic_id,))
    require(ipcc, "interrupts", (0, 229, 4))
    client, glink_signal, smp_signal = 2, 0, 2
    for node, signal in ((glink, glink_signal), (smp2p, smp_signal)):
        require(node, "interrupt-parent", (ipcc_id,))
        require(node, "interrupts", (client, signal, 1))
        require(node, "mboxes", (ipcc_id, client, signal))
    require(glink, "mbox-names", "mpss_smem")
    require(qrtr, "qcom,low-latency", ())
    require(qrtr, "qcom,intents", (0x800, 5, 0x2000, 3, 0x4400, 2))
    require(smem, "memory-region", (phandle(smem_mem),))
    require(smem, "hwlocks", (phandle("/soc/hwlock"), 3))

    require(xo, "compatible", "qcom,waipio-rpmh-clk")
    require(xo, "#clock-cells", (1,))
    require(modem, "clock-names", "xo")
    require(modem, "clocks", (phandle(xo), 0))
    for rail, node in (("cx", cx), ("mx", mx)):
        require(modem, f"{rail}-supply", (phandle(node),))
        require(modem, f"{rail}-uV-uA", (0x180, 100000))
    require(qmp, "compatible", "qcom,waipio-aoss-qmp")
    require(modem, "qcom,qmp", (phandle(qmp),))
    require(mc_virt, "#interconnect-cells", (1,))
    require(aggre2, "#interconnect-cells", (1,))
    mc_virt_id = phandle(mc_virt)
    require(modem, "interconnect-names", "rproc_ddr crypto_ddr")
    require(modem, "interconnects", (mc_virt_id, 3, mc_virt_id, 512,
                                    phandle(aggre2), 43, mc_virt_id, 512))

    # A dynamic-pool request does not grant XNU a physical allocation.
    require(cma, "compatible", "shared-dma-pool")
    require(cma, "reusable", ())
    require(cma, "alloc-ranges", (0, 0, 0, 0xFFFFFFFF))
    _, cma_size = require(cma, "size", (0, 0x2000000))
    _, cma_alignment = require(cma, "alignment", (0, 0x400000))
    if "reg" in properties(cma):
        raise ValueError(f"{cma}: expected a dynamic pool")
    require(rmtfs, "compatible", "qcom,sharedmem-uio")

    # Existing THCL validation supplies ranges and IDs already checked against
    # the same FDT. Include them here so the kernel can cross-check profiles.
    cell = struct.unpack("<28I", topology)
    words = (
        MAGIC, 1, 26, cell[2],
        cell[12], cell[13], cell[10], cell[11], cell[4], cell[5],
        cma_size, cma_alignment, cell[25], cell[22],
        fatal, handover, ready, stop_ack, shutdown_ack, stop,
        client, glink_signal, smp_signal, MSS_DESCRIPTOR_PAS, watchdog_spi, cell[14],
    )
    return struct.pack("<26I", *words)


def prepare(adt, tree, base):
    topology = base["cellular_profile"](tree)
    parse_adt, emit = base["parse_adt"], base["emit"]
    nodes = parse_adt(adt)
    if emit(nodes, "/") != adt:
        raise ValueError("Cannot reproduce original ADT")
    chosen = nodes["/chosen"]
    if chosen.get(base["PROFILE"]) != topology:
        raise ValueError("v156 cellular topology does not match Thor Recovery FDT")
    if PROFILE in chosen:
        raise ValueError(f"{PROFILE} already exists in ADT")
    chosen[PROFILE] = modem_prereqs(tree, topology)
    packed = emit(nodes, "/")
    if parse_adt(packed) != nodes:
        raise ValueError("Modem prerequisites ADT round-trip failed")
    return packed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adt", type=Path)
    parser.add_argument("thor_fdt", type=Path)
    parser.add_argument("topology_script", type=Path)
    args = parser.parse_args()
    base = runpy.run_path(str(args.topology_script.resolve()))
    packed = prepare(args.adt.read_bytes(), args.thor_fdt, base)
    args.adt.write_bytes(packed)
    print(f"Verified {PROFILE} from Thor Recovery FDT")
