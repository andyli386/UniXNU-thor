from pathlib import Path
import difflib,hashlib
p=Path(__file__).resolve().parent
src=p.parent/'v211-cpu-demand/build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
s=src.read_text()
begin=s.index('reportGpuSourceColor(MiniIOSurface')
end=s.index('\n}\n',begin)
inside=s[begin:end]
anchor='\n\tconst uint8_t *pixels = surface->pixels();'
assert inside.count(anchor)==1
new=inside.replace(anchor,'\n\t// All linear color reports have been emitted. The presenter no longer needs\n\t// to sample this surface. Unsupported formats keep their separate budget.\n\tif (initial >= 8 && notable >= 12) {\n\t\treturn;\n\t}\n'+anchor)
changed=s[:begin]+new+s[end:]
rel='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
patch=''.join(difflib.unified_diff(s.splitlines(True),changed.splitlines(True),'a/'+rel,'b/'+rel))
(p/'0001-stop-finished-color-sampling.patch').write_text(patch)
(p/'color-original.inc').write_text('static void\n'+inside+'\n}\n')
(p/'color-candidate.inc').write_text('static void\n'+new+'\n}\n')
print('source',hashlib.sha256(src.read_bytes()).hexdigest(),'patch',hashlib.sha256(patch.encode()).hexdigest())
