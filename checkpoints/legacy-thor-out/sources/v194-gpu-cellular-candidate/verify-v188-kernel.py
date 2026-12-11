import json
import mmap
import subprocess
import sys
from pathlib import Path
import hashlib


out, reference = map(Path, sys.argv[1:3])
if not (out/'v187-patches/display-review.ready').is_file():
    raise SystemExit('Waiting for the idle-gated display probe review before final linking verification')
tag = sys.argv[3]
installer = Path(sys.argv[4])
report = json.loads((out / 'PONG_BUILD_RESULT.json').read_text())
old = json.loads((reference / 'PONG_BUILD_RESULT.json').read_text())
if not report['build_complete'] or any(report[key] != old[key] for key in ('settings', 'reference_commits')):
    raise SystemExit('v188 did not build with the proven v187 settings and exact source refs')
obj = out / 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
work = out / 'build-tree/.cache/xnu-work'
previous_work = reference / 'build-tree/.cache/xnu-work'
previous_obj = reference / 'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'

def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()
display = json.loads((out / 'v170-patches/display-source-hashes.json').read_text())
expected = {display['file']: display['after_sha256']}
for version in (171, 172, 173, 174, 175, 176, 177, 178, 179, 180, 181, 182, 183, 184, 185, 186, 187, 188):
    manifest = out / f'v{version}-patches/xnu.json'
    if manifest.is_file() or version <= 172:
        expected.update(json.loads(manifest.read_text())['after'])
latest_xnu = out / 'v187-patches/xnu.json'
extra_sources = json.loads(latest_xnu.read_text())['after'] if latest_xnu.is_file() else {}
for relative, sha256 in expected.items():
    if digest(work / relative).hex() != sha256:
        raise SystemExit(f'The compiled XNU source differs from the verified patch: {relative}')
device_sources = {}
for version in (173, 174, 175, 176, 177, 178, 179, 180, 181, 182, 183, 184, 185, 186, 187, 188):
    manifest = out / f'v{version}-patches/device.json'
    if manifest.is_file() or version < 179:
        device_sources.update(json.loads(manifest.read_text()))
for relative, sha256 in device_sources.items():
    path = out / 'device' / relative
    if path.resolve(strict=True) != path or not path.is_relative_to(out / 'device') or digest(path).hex() != sha256:
        raise SystemExit(f'The compiled device source differs from the verified patch: {relative}')

tracked = (
    ('iokit', 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'),
    ('iokit', 'iokit/Kernel/IOStartIOKit.cpp'),
    ('iokit', 'iokit/Kernel/MiniIOSurface.cpp'),
    ('osfmk', 'osfmk/arm/arm_init.c'),
    ('bsd', 'bsd/kern/kern_exec.c'),
    ('bsd', 'bsd/dev/pong_fts.c'),
    ('osfmk', 'osfmk/arm64/arm_vm_init.c'),
)
tracked_sources = dict((relative, subsystem) for subsystem, relative in tracked)
for relative in extra_sources:
    if Path(relative).suffix in {'.c', '.cpp'}:
        tracked_sources.setdefault(relative, relative.split('/', 1)[0])
for relative, subsystem in tracked_sources.items():
    path = Path(relative)
    suffix = 'o.json' if path.suffix == '.c' else 'cpo.json'
    metadata = obj / subsystem / 'DEVELOPMENT' / f'{path.stem}.{suffix}'
    record = json.JSONDecoder().raw_decode(metadata.read_text().lstrip())[0]
    actual = (Path(record['directory']) / record['file']).resolve()
    if actual == work / relative:
        print(f'Verified compiler provenance for {relative}', flush=True)
    elif actual == previous_work / relative:
        derived = metadata.with_suffix('')
        old_derived = previous_obj / derived.relative_to(obj)
        if digest(work / relative) != digest(actual) or digest(derived) != digest(old_derived):
            raise SystemExit(f'Stale derived object for {relative}')
        print(f'Verified byte-identical v184 source and object for {relative}', flush=True)
    else:
        raise SystemExit(f'Incorrect compiler source for {relative}: {actual}')




source_record = json.loads((out / 'v170-patches/integrated-sources.json').read_text())
adreno = out / 'device/drivers/PongAdreno'
for relative, digest_hex in source_record.items():
    expected_digest = device_sources.get('drivers/PongAdreno/' + relative, digest_hex)
    if digest(adreno / relative).hex() != expected_digest:
        raise SystemExit(f'Unexpected source at {relative}')
print('Verified integrated Adreno source identities.', flush=True)

linked = subprocess.check_output(
    ['/usr/bin/nm', '-gUj', str(out / 'kernel/mach.development.pong')], text=True
).splitlines()
required = {
    '_pong_thor_mss_probe', '_qcom_smem_mss_ready', '_thor_modem_smem_admitted',
    '_thor_switcher_gpu_fence_record', '_thor_switcher_gpu_event',
    '_pong_ufs_factory_nv', '_pong_adreno_irq_generation',
    '_thor_modem_dma_lease', '_pong_thor_rmtfs_preflight',
    '_thor_modem_reserve_boot_dma', '_thor_modem_get_boot_dma_ranges',
}
required.update({'_pong_thor_modem_fw_preflight', '_qcom_smem_mss_publish_stop', '_pong_smem_lock', '_pong_smem_unlock', '_pong_gpu_swipe_snapshot'})
for version in (184, 185, 186, 187, 188):
    required.update((out / f'v{version}-patches/linked-symbols.txt').read_text().splitlines())
if missing := required.difference(linked):
    raise SystemExit(f'Missing expected linked definitions: {sorted(missing)}')
driver = out / 'build-tree/build/pong-adreno/PongAdrenoCp.o'
imports = subprocess.check_output(['/usr/bin/nm', '-uj', str(driver)], text=True).splitlines()
if '_clear_wait' not in imports:
    raise SystemExit('The v159 Adreno interrupt race fix was not compiled')
print('Verified v162 modem entry points, retained frame diagnostics, and Adreno wait import', flush=True)

for component_dir, object_name, archive_name, marker in (
    ('pong-adreno', 'NativeAdrenoPublish.o', 'libPongAdrenoPlatform.a', b'THOR GPU V183: owner='),
    ('native-ufs', 'PongUfsTransport.o', 'libNativeUfs.a', b'THOR MODEM FW V182: slot=%c pas=4 metadata='),
    ('pong-power', 'PongPlatformResources.o', 'libPongPower.a', b'THOR SMP2P V183: item=428 state='),
    ('pong-power', 'PongPlatformResources.o', 'libPongPower.a', b'THOR SMP2P V182: post-aoss-ack'),
):
    component = out / 'build-tree/build' / component_dir
    for artifact in (component / object_name, component / archive_name):
        if marker not in artifact.read_bytes():
            raise SystemExit(f'Component source marker missing in {artifact}')
    print(f'Verified component object and archive: {component_dir}', flush=True)

# Verify the actual BO chunk bound in the compiled allocator as well as its
# periodic telemetry. The previous implementation did not store this bound.
allocator = '__ZN22NativeAdrenoUserClient4freeEv'
def has_chunk_store(path):
    asm = subprocess.check_output(['xcrun', 'llvm-objdump', '--no-show-raw-insn',
                                   '--disassemble-symbols=' + allocator, str(path)], text=True)
    lines = [' '.join(line.split(':', 1)[1].split()) for line in asm.splitlines()
             if ':' in line and line.split(':', 1)[0].strip().isalnum()]
    return any(left.startswith('add x10, x10, #0x80') and right.startswith('str x10, [x19, #0x8]')
               for left, right in zip(lines, lines[1:]))

bo_object = Path('build-tree/build/pong-adreno/NativeAdrenoUserClient.o')
if has_chunk_store(reference.parent / 'v184-cellular' / bo_object):
    raise SystemExit('Unexpected initialized-chunk store in the v184 reference allocator')
for artifact in (out / bo_object, out / 'kernel/mach.development.pong', out / 'kernel/kernel-ipados18-thor.macho'):
    if not has_chunk_store(artifact):
        raise SystemExit(f'BO chunk bound store missing from allocator in {artifact}')
print('Verified allocated BO chunk bound in the ARM64 allocator and both linked kernels.', flush=True)

callback = '_pong_thor_mss_after_metadata'
ufs_object = out / 'build-tree/build/native-ufs/PongUfsTransport.o'
power_object = out / 'build-tree/build/pong-power/PongPlatformResources.o'
relocations = subprocess.check_output(['xcrun', 'llvm-objdump', '-r', str(ufs_object)], text=True)
if not any(line.split()[-2:] == ['ARM64_RELOC_BRANCH26', callback] for line in relocations.splitlines()):
    raise SystemExit('NativeUfs lacks the post-metadata ARM64 call relocation')
if callback not in subprocess.check_output(['/usr/bin/nm', '-gUj', str(power_object)], text=True).splitlines():
    raise SystemExit('PongPower lacks the modem phase callback definition')
for binary in (out / 'kernel/mach.development.pong', out / 'kernel/kernel-ipados18-thor.macho'):
    linked_callback = subprocess.check_output(['/usr/bin/nm', '-m', str(binary)], text=True)
    if not any(line.endswith('(__TEXT_EXEC,__text) external ' + callback) for line in linked_callback.splitlines()):
        raise SystemExit(f'Expected an external text definition of the modem phase callback in {binary}')
print('Verified NativeUfs ARM64 post-metadata call and PongPower definition in both kernels.', flush=True)
for stage in sum((json.loads((out / f'v{v}-patches/linked-stages.json').read_text()) for v in (184,185,186,187,188)), []):
    artifacts = [out / member for member in stage['artifacts']]
    for artifact in artifacts:
        if artifact.resolve(strict=True) != artifact or stage['marker'].encode() not in artifact.read_bytes():
            raise SystemExit(f'Expected stage marker missing in {artifact}')
    print(f"Verified v185 intermediate object and archive for {stage['marker']!r}", flush=True)

extra_markers = (out / 'v188-patches/markers.txt').read_text().splitlines() + (out / 'v187-patches/markers.txt').read_text().splitlines() + (out / 'v186-patches/markers.txt').read_text().splitlines() + (out / 'v185-patches/markers.txt').read_text().splitlines() + (out / 'v184-patches/markers.txt').read_text().splitlines() + (out / 'v183-patches/markers.txt').read_text().splitlines() + (out / 'kernel-markers.txt').read_text().splitlines() + (out / 'v182-patches/markers.txt').read_text().splitlines()
display_markers = (out / 'v181-patches/display-markers.txt').read_text().splitlines()
if not any(display_markers):
    raise SystemExit('Expected linked v181 display diagnostics')
settings_runtime = out / 'runtime/libpong-settings-v185.dylib'
runtime_manifest = json.loads((out / 'v185-patches/runtime.json').read_text())
runtime_hashes = dict(runtime_manifest['payloads'])
runtime_v188 = json.loads((out / 'v188-patches/runtime.json').read_text())
if runtime_v188.get('intermediate_only'):
    raise SystemExit('Cannot release an intermediate v188 runtime')
runtime_hashes.update((name, record['sha256']) for name, record in runtime_v188['payloads'].items())
for name, hexdigest in runtime_hashes.items():
    if digest(out / 'runtime' / name).hex() != hexdigest:
        raise SystemExit(f'Runtime differs from the verified v188 payload set: {name}')
old_settings = (reference.parent / 'v184-cellular/runtime/libpong-settings-v180.dylib').read_bytes()
markers = [
    b'PONG GPU SUBMIT REJECT V160:',
    b'THOR MODEM V160: dma=',
    b'PONG SWITCHER V159 FENCE SUMMARY:',
    b'PONG SWITCHER V158 PRODUCER SUMMARY:',
    b'THOR MODEM V158: prereqs=fdt-verified',
    f'/private/var/pong/libpong-ui-{tag}.dylib'.encode(),
    (out / 'runtime/PongMetalBridge.dylib').read_bytes(),
    (out / 'runtime/libpong-ui.dylib').read_bytes(),
    settings_runtime.read_bytes(),
    b'/private/var/pong/libpong-settings-v185.dylib',
    b'THOR SETTINGS V180: Preferences diagnostic armed',
    b'THOR SETTINGS V180: staged ',
    b'Pong Settings: Trace ',
    *(marker.encode() for marker in display_markers if marker),
    installer.read_bytes(),
] + [marker.encode() for marker in extra_markers if marker]
console = out / 'v172-patches/console'
for name, expected_sha in json.loads((console / 'SHA256.json').read_text()).items():
    if digest(console / name).hex() != expected_sha:
        raise SystemExit(f'Unexpected v172 diagnostic payload or source: {name}')
if digest(work / 'bsd/kern/thor_console_v172_payload.h') != digest(console / 'thor_console_v172_payload.h'):
    raise SystemExit('Verified v172 console payload header did not reach the v185 build tree.')
markers.append((console / 'libpong-console-v172.dylib').read_bytes())
if len(sys.argv) > 5:
    markers.append(Path(sys.argv[5]).read_bytes())
if len(extra_markers) < 2:
    raise SystemExit('Expected linked cellular component markers')
for name in ('mach.development.pong', 'kernel-ipados18-thor.macho'):
    path = out / 'kernel' / name
    with path.open('rb') as fp, mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ) as image:
        if image[:4] != b'\xcf\xfa\xed\xfe':
            raise SystemExit(f'Invalid v185 Mach-O header: {name}')
        for marker in markers:
            if image.find(marker) == -1:
                ident = repr(marker) if len(marker) < 128 else hashlib.sha256(marker).hexdigest()
                raise SystemExit(f'Missing v185 linked payload or marker in {name}: {ident}')
        if image.find(old_settings) != -1:
            raise SystemExit(f'Linked stale v184 Settings payload in {name}')
        for removed in (b'PONG GPU IRQ RETIRE V164:', b'PONG GPU WAIT V164:', b'PONG DISPLAY V164:',
                        b'PONG GPU PREWARM V168:', b'irq_recheck_skips=%u'):
            if image.find(removed) != -1:
                raise SystemExit(f'Linked a rolled-back graphics path: {name} {removed!r}')
    print(f'Verified v187 linkage in {name} ({path.stat().st_size} bytes)', flush=True)
