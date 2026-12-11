from pathlib import Path
import os

out = Path(__file__).resolve().parent
before = os.fsencode(out.parent / 'v180-storage-trace')
after = os.fsencode(out)
build = out / 'build-tree/build/xnu'
if build.resolve(strict=True) != build or (out / 'build-in-progress').exists():
    raise SystemExit('Expected inactive isolated XNU build directory')

count = 0
for path in build.rglob('*'):
    if not path.is_file() or path.is_symlink() or path.suffix == '.json':
        continue
    if path.name != 'Makefile' and '-denylist-' not in path.name and path.suffix not in {
        '.d', '.filelist', '.exp', '.map', '.h', '.inc', '.make', '.mk', '.rsp', '.txt'
    }:
        continue
    info = path.stat()
    if info.st_size > 4 * 1024**2:
        continue
    data = path.read_bytes()
    if before not in data or b'\x00' in data:
        continue
    path.write_bytes(data.replace(before, after))
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    count += 1

obj = build / 'ios-obj/DEVELOPMENT_ARM64_PONG'
for rel in ('iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo',
            'iokit/DEVELOPMENT/IOStartIOKit.cpo',
            'iokit/DEVELOPMENT/MiniIOSurface.cpo',
            'osfmk/DEVELOPMENT/arm_init.o',
            'bsd/DEVELOPMENT/kern_exec.o',
            'bsd/DEVELOPMENT/kern_exit.o',
            'bsd/DEVELOPMENT/pong_fts.o',
            'osfmk/DEVELOPMENT/arm_vm_init.o'):
    for candidate in (obj / rel, obj / (rel + '.json')):
        if candidate.exists() and candidate.resolve() != candidate:
            raise SystemExit(f'Unexpected link for derived object {candidate}')
        candidate.unlink(missing_ok=True)

for makefile in obj.glob('*/DEVELOPMENT/Makefile'):
    if before in makefile.read_bytes():
        raise SystemExit(f'Generated Makefile retains a v180 path: {makefile}')
print(f'Rebased {count} generated XNU files and marked the verified units for recompilation.')
