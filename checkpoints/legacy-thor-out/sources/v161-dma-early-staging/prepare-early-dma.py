from pathlib import Path
import difflib
import sys

stage, base = map(Path, sys.argv[1:])
name = 'osfmk/arm/arm_init.c'
old_init = (base / name).read_text()
source = (stage / 'new-low-dma.c.txt').read_text()
assert old_init.count('bool thor_modem_smem_admitted;\n') == 1
init = old_init.replace('bool thor_modem_smem_admitted;\n\n', f'bool thor_modem_smem_admitted;\n\n{source}', 1)
init = init.replace('{ "pong-modem-metadata", 0x10000, 0 },', '{ "pong-modem-metadata", THOR_MODEM_METADATA_SIZE, 0 },', 1)
init = init.replace('{ "pong-rmtfs-dma", 0x280000, 0 },', '{ "pong-rmtfs-dma", THOR_MODEM_RMTFS_SIZE, 0 },', 1)
anchor = '    for (unsigned i = 0; i < 2; i++) {\n        const uint64_t start = leases[i].base;'
assert init.count(anchor) == 1
init = init.replace(anchor, '''    uint64_t early[4];
    const bool reserved = !invalid && (missing & 3) == 3 && thor_modem_get_boot_dma_ranges(early);
    if (reserved) {
        leases[0].base = early[0];
        leases[1].base = early[2];
        missing &= ~3u;
    }
''' + anchor, 1)
anchor = '''    } else {
        printf("THOR MODEM V160: dma=validated metadata=0x%llx+0x%llx rmtfs=0x%llx+0x%llx\\n",'''
assert init.count(anchor) == 1
init = init.replace(anchor, '''    } else if (reserved) {
        printf("THOR MODEM V161: dma=reserved source=owned-bank-tail metadata=0x%llx+0x%llx rmtfs=0x%llx+0x%llx\\n",
            (unsigned long long)leases[0].base, (unsigned long long)leases[0].bytes,
            (unsigned long long)leases[1].base, (unsigned long long)leases[1].bytes);
''' + anchor, 1)
begin = init.index('                    for (unsigned row = 0; row < 4; row++) {')
end = init.index('                    printf("THOR CELL:', begin)
init = init[:begin] + '                    thor_modem_check_carveouts(cell, &invalid, &overlap);\n' + init[end:]
begin = init.index('                            if (modem[0] != 0x384d4854')
end = init.index('                                printf("THOR MODEM V158: rejected', begin)
init = init[:begin] + '                            if (invalid != 0 || overlap != 0 || !thor_modem_prereqs_match(cell, modem)) {\n' + init[end:]
(stage / 'new' / name).write_text(init)
vm_name = 'osfmk/arm64/arm_vm_init.c'
old_vm = (base / vm_name).read_text()
anchor = 'SECURITY_READ_ONLY_LATE(uint64_t) pong_ram_bytes;\n'
assert old_vm.count(anchor) == 1
vm = old_vm.replace(anchor, anchor + 'extern void thor_modem_reserve_boot_dma(boot_args *);\n', 1)
anchor = '    gPhysSize = real_phys_size = pong_ram_ranges[0].end - gPhysBase;\n'
assert vm.count(anchor) == 1
vm = vm.replace(anchor, '    thor_modem_reserve_boot_dma(args);\n' + anchor, 1)
(stage / 'new' / vm_name).write_text(vm)
with (stage / 'thor-v161-early-dma-xnu.patch').open('w') as patch:
    for path, left, right in [(name, old_init, init), (vm_name, old_vm, vm)]:
        patch.write(f'diff --git a/{path} b/{path}\n')
        patch.writelines(difflib.unified_diff(left.splitlines(keepends=True), right.splitlines(keepends=True), f'a/{path}', f'b/{path}'))
