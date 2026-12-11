from pathlib import Path
import re
import subprocess

out = Path(__file__).resolve().parent
disassembly = subprocess.check_output([
    '/usr/bin/xcrun', 'llvm-objdump',
    '--disassemble-symbols=_minisandbox_policy_syscall',
    str(out / 'kernel/mach.development.pong'),
], text=True)
(out / 'minisandbox-v156.disasm').write_text(disassembly)
lines = disassembly.splitlines()
calls = [i for i, line in enumerate(lines) if re.search(r'\bbl\s+.*<_copyinstr>', line)]
if len(calls) != 3:
    raise RuntimeError(f'Expected 3 sandbox copyinstr calls, saw {len(calls)}')
for i in calls:
    args = lines[max(0, i-7):i]
    writes_x3 = [line for line in args if re.search(r'\bx3,', line)]
    if not writes_x3 or not re.search(r'\b(?:add|sub)\s+x3,\s*(?:sp|x29),', writes_x3[-1]):
        raise RuntimeError('\n'.join(args + [lines[i]]))
    print(writes_x3[-1].strip())
    print(lines[i].strip())
print('Verified all 3 linked ARM64 sandbox copyinstr calls use stack length outputs.')
