from pathlib import Path
import difflib

root=Path(__file__).resolve().parent
v162=root.parent/'v162-switcher-rfs'
for target,scope,origin,names in (
    ('v163-thor-nativeufs-modem.patch','ufs',v162/'device/drivers/NativeUfs',sorted(p.name for p in (root/'ufs').glob('*'))),
    ('v163-thor-modem-firmware-xnu.patch','xnu',v162/'build-tree/.cache/xnu-work',['bsd/kern/kern_exec.c']),
):
    chunks=[]
    for name in names:
        src=origin/name
        before=src.read_text().splitlines(keepends=True) if src.is_file() else []
        after=(root/scope/name).read_text().splitlines(keepends=True)
        if before==after:
            continue
        chunks.append(f'diff --git a/{name} b/{name}\n')
        if not src.is_file():
            chunks.append('new file mode 100644\n')
        chunks.extend(difflib.unified_diff(before,after,fromfile=f'a/{name}' if src.is_file() else '/dev/null',tofile=f'b/{name}'))
    (root/target).write_text(''.join(chunks))
