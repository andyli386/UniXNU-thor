"""Run against an unmodified v157 ADT and a captured Thor Recovery FDT."""

import argparse
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import unittest


def tests(adt, fdt, base_script):
    audit = runpy.run_path(str(Path(__file__).with_name("prepare-modem-prereqs-v158.py")))
    base = runpy.run_path(str(base_script.resolve()))
    original = adt.read_bytes()
    topology = base["cellular_profile"](fdt)
    parse_adt, emit = base["parse_adt"], base["emit"]

    class ModemPrereqs(unittest.TestCase):
        def test_stock_fdt_and_adt(self):
            changed = audit["prepare"](original, fdt, base)
            nodes = parse_adt(changed)
            prop = nodes["/chosen"].pop(audit["PROFILE"])
            words = struct.unpack("<26I", prop)
            self.assertEqual(words[:4], (0x384D4854, 1, 26, struct.unpack("<28I", topology)[2]))
            self.assertEqual(words[10:14], (0x2000000, 0x400000, 0x280000, 1))
            self.assertEqual(words[16:24], (1, 3, 7, 0, 2, 0, 2, 4))
            self.assertEqual(emit(nodes, "/"), original)
            with self.assertRaisesRegex(ValueError, "already exists"):
                audit["prepare"](changed, fdt, base)

        def test_wrong_topology_crc(self):
            nodes = parse_adt(original)
            chosen = nodes["/chosen"]
            wrong = bytearray(chosen[base["PROFILE"]])
            wrong[8] ^= 1
            chosen[base["PROFILE"]] = bytes(wrong)
            with self.assertRaisesRegex(ValueError, "does not match Thor Recovery FDT"):
                audit["prepare"](emit(nodes, "/"), fdt, base)

        def test_wrong_ready_route(self):
            with tempfile.TemporaryDirectory() as directory:
                edited = Path(directory) / "ready-route.dtb"
                shutil.copyfile(fdt, edited)
                node = "/soc/remoteproc-mss@04080000"
                values = subprocess.check_output(
                    ["fdtget", "-t", "x", str(edited), node, "interrupts-extended"], text=True
                ).split()
                values[11] = "4"
                subprocess.check_call(["fdtput", "-t", "x", str(edited), node, "interrupts-extended", *values])
                with self.assertRaisesRegex(ValueError, "interrupts-extended"):
                    audit["modem_prereqs"](edited, topology)

        def test_cma_has_no_fixed_address(self):
            with tempfile.TemporaryDirectory() as directory:
                edited = Path(directory) / "fixed-cma.dtb"
                shutil.copyfile(fdt, edited)
                subprocess.check_call([
                    "fdtput", "-t", "x", str(edited), "/reserved-memory/linux,cma",
                    "reg", "0", "81000000", "0", "2000000"
                ])
                with self.assertRaisesRegex(ValueError, "expected a dynamic pool"):
                    audit["modem_prereqs"](edited, topology)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ModemPrereqs)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v157_adt", type=Path)
    parser.add_argument("recovery_fdt", type=Path)
    parser.add_argument("topology_script", type=Path)
    args = parser.parse_args()
    raise SystemExit(not tests(args.v157_adt, args.recovery_fdt, args.topology_script))
