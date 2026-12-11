from pathlib import Path
import json
import os
import shutil
import subprocess
import sys


def run(command, *, cwd=None, log=None):
    out = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log is not None:
        log.write_bytes(out.stdout)
    if out.returncode != 0:
        print(out.stdout.decode(errors='replace').splitlines()[-40:])
        raise SystemExit(out.returncode)
    return out.stdout.decode()


def stage_check(baseline, staged_dir, files, patch):
    copy = staged_dir.parent / f'apply-{staged_dir.name}'
    for name in files:
        to = copy / name
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(baseline / name, to)
    run(['/usr/bin/patch', '-p1', '-i', str(patch)], cwd=copy)
    for name in files:
        assert (copy / name).read_bytes() == (staged_dir / name).read_bytes(), name


def check_symbols(obj, required):
    out = run(['/usr/bin/nm', str(obj)])
    for symbol in required:
        assert symbol in out, symbol


here = Path(__file__).resolve().parent
base = Path(sys.argv[1])
objroot = base / 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
xnu = base / 'build-tree/.cache/xnu-work'
power = base / 'device/drivers/PongPower'
src_arm = 'osfmk/arm/arm_init.c'
stage_check(xnu, here / 'xnu', [src_arm], here / 'thor-v160-mss-xnu.patch')
stage_check(power, here / 'power', ['QcomSmem.c', 'PongPlatformResources.cpp'],
            here / 'thor-v160-mss-power.patch')

record = json.JSONDecoder().raw_decode(
    (objroot / 'osfmk/DEVELOPMENT/arm_init.o.json').read_text())[0]
command = record['arguments']
output = here / 'arm_init.o'
command[command.index(record['file'])] = str(here / 'xnu' / src_arm)
command[command.index('-o') + 1] = str(output)
assert not any(entry in ('-MF', '-MD', '-MMD', '-MJ', '-save-temps') for entry in command)
run(command, cwd=record['directory'], log=here / 'arm-init-arm64.log')
check_symbols(output, ['_arm_init', '_thor_modem_smem_admitted'])
assert b'THOR MODEM V160: dma=validated' in output.read_bytes()
print('Exact iPhoneOS XNU arm_init command replay passed')

sys.path.insert(0, str(base / 'device/scripts'))
import pong_paths  # noqa: E402

os.environ['DEVELOPER_DIR'] = str(pong_paths.developer_dir())
sdk = run(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path']).strip()
framework = base / 'build-tree/.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
out = base / 'build-tree/build/pong-power'
flags = [
    '-target', 'arm64-apple-ios18.0', '-isysroot', sdk, '-mkernel', '-ffreestanding',
    '-fno-builtin', '-fno-stack-protector', '-mgeneral-regs-only', '-fblocks', '-O2',
    '-DKERNEL=1', '-DKERNEL_PRIVATE=1', '-DXNU_KERNEL_PRIVATE=1', '-DARM64_BOARD_CONFIG_PONG=1',
    '-I' + str(framework / 'PrivateHeaders'), '-I' + str(framework / 'Headers'),
    '-I' + str(power), '-I' + str(out), '-I' + str(pong_paths.sheng_root() / 'package'),
    '-Wno-deprecated-declarations',
]
for filename, symbol in [('QcomSmem.c', '_qcom_smem_mss_ready'),
                         ('PongPlatformResources.cpp', '_pong_thor_mss_probe')]:
    cpp = filename.endswith('.cpp')
    path = here / f'{Path(filename).stem}.o'
    command = ['xcrun', 'clang++' if cpp else 'clang', *flags]
    if cpp:
        command += ['-std=gnu++17', '-fno-exceptions', '-fno-rtti']
    run(command + ['-c', str(here / 'power' / filename), '-o', str(path)],
        log=here / f'{Path(filename).stem}-arm64.log')
    check_symbols(path, [symbol])
print('Exact PongPower iPhoneOS kernel ABI compile passed')

# Reuse the v159 read-only fixture and extend the cached boundary cases.
fixture = (base.parent / 'v159-cell-staging.kmRBhGCW/smem-ready-test.c').read_text()
anchor = 'int main(void)\n'
assert fixture.count(anchor) == 1
fixture = fixture.replace(anchor, (here / 'smem-test.c.in').read_text() + anchor)
anchor = '    setup();\n    assert(!munmap(fixture, REGION));'
assert fixture.count(anchor) == 1
fixture = fixture.replace(anchor, '''    setup_cached(); outcome("cached ready", QcomSmemOk, 1);
    setup_cached(); wr(CACHED_SIGNAL + 36, 1); outcome("cached ready clear", QcomSmemOk, 0);
    setup_cached(); wr(CACHED_ENTRY, (428u << 16) | 0xa5a5u); outcome("cached miss", QcomSmemMissing, 0);
    setup_cached(); wr(CACHED_ENTRY + 4, 68); outcome("cached data below free mark", QcomSmemCorrupt, 0);
    setup_cached(); wr(PART + 16, PART_SIZE - 32); outcome("short cached header", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY + 8, 65); outcome("invalid cached padding", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY + 4, 63); outcome("unaligned cached data", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY, 0); outcome("bad cached canary", QcomSmemCorrupt, 0);
    setup(); wr(ENTRY, 0); outcome("uncached corruption never falls back", QcomSmemCorrupt, 0);
    setup();
    assert(!munmap(fixture, REGION));''')
(here / 'smem-ready-test.c').write_text(fixture)

for name, extra in [('dma-test', []), ('smem-ready-test', ['-I' + str(power), str(here / 'power/QcomSmem.c')])]:
    exe = here / name
    run(['xcrun', 'clang', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-O1',
         '-fsanitize=address,undefined', str(here / f'{name}.c'), *extra, '-o', str(exe)])
    print(run([str(exe)]).strip())
