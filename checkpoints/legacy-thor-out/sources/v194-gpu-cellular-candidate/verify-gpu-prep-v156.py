from pathlib import Path
import re
import subprocess

out = Path(__file__).resolve().parent
binary = str(out / 'kernel/mach.development.pong')
symbols = subprocess.check_output(['/usr/bin/nm', '-j', binary], text=True)
targets = [symbol for symbol in symbols.splitlines()
           if re.fullmatch(r'__ZN18NativeAdrenoMemory13prepareSystemE\w+', symbol)]
if len(targets) != 1:
    raise RuntimeError(f'Expected one linked GPU page preparation function, got {targets}')
disassembly = subprocess.check_output([
    '/usr/bin/xcrun', 'llvm-objdump', f'--disassemble-symbols={targets[0]}', binary
], text=True)
(out / 'gpu-prepare-v156.disasm').write_text(disassembly)
for expected in ['NativeAdrenoMaintainPhysicalSpans', 'NativeAdrenoReassertWriteCombined']:
    if not re.search(r'\bbl\s+[^\n]+<' + r'[^>]*' + expected, disassembly):
        raise RuntimeError(f'Missing call from linked prepareSystem to {expected}')
if 'NativeAdrenoMaintainPhysicalPages' in disassembly:
    raise RuntimeError('Linked prepareSystem has the old per-span maintenance call')
print('Verified linked ARM64 GPU page preparation batches fragmented spans and reasserts WC.')
