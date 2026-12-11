#!/usr/bin/env python3
"""Build and run the portable admission tests; no phone or image access."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
build = root / "build"
build.mkdir(exist_ok=True)
source = root / "tests/icc-admission-test.cpp"
binary = build / "icc-admission-test"
command = ["xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
           "-Wno-unused-function", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
           "-I" + str(root / "device/drivers/PongPower"), str(source), "-o", str(binary)]
compiled = subprocess.run(command, text=True, capture_output=True)
(build / "host-compile.log").write_text(compiled.stdout + compiled.stderr)
if compiled.returncode:
    raise SystemExit(compiled.stdout + compiled.stderr)
executed = subprocess.run([str(binary)], text=True, capture_output=True)
(build / "host-tests.log").write_text(executed.stdout + executed.stderr)
(build / "host-test-result.json").write_text(json.dumps({
    "compile_command": command,
    "compile_exit": compiled.returncode,
    "test_exit": executed.returncode,
    "sanitizers": ["address", "undefined"],
    "device_access": False,
    "result": executed.stdout.strip(),
}, indent=2) + "\n")
print(executed.stdout, end="")
if executed.returncode:
    raise SystemExit(executed.stderr or executed.returncode)
