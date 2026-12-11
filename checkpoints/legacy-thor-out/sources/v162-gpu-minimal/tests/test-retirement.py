#!/usr/bin/env python3
"""Run both actual BO finish bodies with a forced cache-hit interleaving."""
from pathlib import Path
import re
import subprocess
import sys

test = Path(__file__).resolve().parent
out = test.parent.parent
legacy = out / "v159-turnip-staging/mesa-prepared/src/freedreno/vulkan/tu_knl_darwin.cc"
patched = test.parent / "src/tu_knl_darwin.cc"

for variant, source in (("legacy", legacy), ("patched", patched)):
    match = re.search(r"^static void\ndarwin_bo_finish\(.*?\n}\n", source.read_text(), re.M | re.S)
    if match is None:
        raise SystemExit(f"Missing source body: {source}")
    (test / f"{variant}.inc").write_text(match.group(0))

for variant in ("legacy", "patched"):
    executable = test / f"retire-{variant}"
    subprocess.run([
        "/usr/bin/clang++", "-std=c++17", "-O1", "-g", "-Werror", "-Wall", "-Wextra",
        "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-pthread",
        f'-DFINISH_SOURCE="{variant}.inc"', str(test / "retirement.cc"), "-o", str(executable),
    ], check=True)
    subprocess.run([str(executable), variant], check=True)
