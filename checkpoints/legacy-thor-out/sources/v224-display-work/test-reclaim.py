from pathlib import Path
import subprocess
src=Path('candidate/iokit/Kernel/MiniIOSurface.cpp').read_text()
fb=Path('candidate/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
assert 'MiniIOSurfaceClearKeptUntil([]' in fb and 'queued = self->fSwapsWaiting != 0' in fb
def get(start,end):
 a=src.index(start);return src[a:src.index(end,a)]
globals=get('static struct {\n\tIOBufferMemoryDescriptor * memory;', 'static uint64_t         gSurfaceKeptBytes;')
clear=get('void\nMiniIOSurfaceClearKeptUntil(', 'static void\nsurfaceMemoryClear(')
take=get('static IOBufferMemoryDescriptor *\nsurfaceMemory(', '\tfor (unsigned attempt = 0; memory == NULL')
cpp=Path('test-reclaim.in.cpp').read_text().replace('/* GLOBALS */',globals).replace('/* CLEAR */',clear).replace('/* TAKE */',take+'\treturn memory;\n}\n')
Path('test-reclaim.generated.cpp').write_text(cpp)
for mode,flags in [('asan',['-fsanitize=address,undefined']),('normal',[])]:
 subprocess.run(['xcrun','clang++','-std=c++17','-O1','-g','-pthread',*flags,'test-reclaim.generated.cpp','-o','test-reclaim-'+mode],check=True)
 subprocess.run(['./test-reclaim-'+mode],check=True)
