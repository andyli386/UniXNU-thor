import os, shlex, subprocess, sys
from pathlib import Path

stage = Path(__file__).resolve().parent
base = stage.parent / "v162-switcher-rfs"
device = base / "device"
sys.path.insert(0, str(device / "scripts"))
import pong_paths

framework = base / "build-tree/.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A"
env = dict(os.environ, DEVELOPER_DIR=str(pong_paths.developer_dir()))
sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], env=env, text=True).strip()
cmd = ["xcrun", "clang++", "-target", "arm64-apple-ios18.0", "-isysroot", sdk,
    "-mkernel", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
    "-mgeneral-regs-only", "-fblocks", "-O2", "-DKERNEL=1", "-DKERNEL_PRIVATE=1",
    "-DXNU_KERNEL_PRIVATE=1", "-DARM64_BOARD_CONFIG_PONG=1",
    "-I" + str(framework / "PrivateHeaders"), "-I" + str(framework / "Headers"),
    "-I" + str(stage / "after"), "-I" + str(device / "drivers/PongPower"),
    "-I" + str(base / "build-tree/build/pong-power"), "-I" + str(pong_paths.sheng_root() / "package"),
    "-Wno-deprecated-declarations", "-std=gnu++17", "-fno-exceptions", "-fno-rtti",
    "-c", str(stage / "after/PongPlatformResources.cpp"), "-o", str(stage / "power-arm64.o")]
(stage / "power-arm64-command.txt").write_text(shlex.join(cmd) + "\n")
with (stage / "power-arm64.log").open("w") as output:
    subprocess.run(cmd, env=env, stdout=output, stderr=subprocess.STDOUT, check=True)
print("Production Darwin24 ARM64 object compiled")
