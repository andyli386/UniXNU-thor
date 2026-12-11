#!/usr/bin/env python3
"""Compile the staged resource TU against v188's prepared headers, read-only.

Output is isolated in this staging directory. No archive/image is replaced.
"""
import json
import os
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
baseline = root.parent / "v188-candidate"
framework = baseline / "build-tree/.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A"
build = root / "build"
build.mkdir(exist_ok=True)
developer = subprocess.check_output(["xcode-select", "-p"], text=True).strip()
env = dict(os.environ, DEVELOPER_DIR=developer)
sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], env=env, text=True).strip()
source = root / "device/drivers/PongPower/PongPlatformResources.cpp"
obj = build / "PongPlatformResources.o"
command = ["xcrun", "clang++", "-target", "arm64-apple-ios18.0", "-isysroot", sdk,
           "-mkernel", "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-mgeneral-regs-only",
           "-fblocks", "-O2", "-DKERNEL=1", "-DKERNEL_PRIVATE=1", "-DXNU_KERNEL_PRIVATE=1",
           "-DARM64_BOARD_CONFIG_PONG=1", "-I" + str(framework / "PrivateHeaders"),
           "-I" + str(framework / "Headers"), "-I" + str(root / "device/drivers/PongPower"),
           "-I" + str(build), "-I" + str(baseline / "build-tree/package"),
           "-Wno-deprecated-declarations", "-std=gnu++17", "-fno-exceptions", "-fno-rtti",
           "-c", str(source), "-o", str(obj)]
compiled = subprocess.run(command, env=env, text=True, capture_output=True)
(build / "arm64-compile.log").write_text(compiled.stdout + compiled.stderr)
(build / "arm64-compile-result.json").write_text(json.dumps({
    "command": command,
    "exit_code": compiled.returncode,
    "output": str(obj),
    "headers_read_from": str(framework),
    "device_access": False,
    "image_or_archive_replaced": False,
}, indent=2) + "\n")
if compiled.returncode:
    raise SystemExit(compiled.stdout + compiled.stderr)
print("PASS: staged PongPlatformResources.cpp compiled for arm64-apple-ios18.0")
