from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
a=(p/'base/MiniIOSurface.cpp').read_text()
prefix='''
#include <CoreVideo/CoreVideo.h>
#include <IOSurface/IOSurface.h>
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#define FOURCC(a,b,c,d) (uint32_t(a)<<24 | uint32_t(b)<<16 | uint32_t(c)<<8 | uint32_t(d))
struct Plane { uint32_t width,height,bytesPerRow,bytesPerElement,elementWidth,elementHeight,size; };
struct Surface { Plane planes[1]; uint32_t alloc;void release(){} };
struct Props {uint32_t row,alloc;};
uint32_t dictNumber(Props *p,const char *k,uint32_t missing){if(!strcmp(k,"IOSurfaceBytesPerRow"))return p->row?p->row:missing;assert(!strcmp(k,"IOSurfaceAllocSize"));return p->alloc?p->alloc:missing;}
void describeComponents(Plane*,uint32_t){}
#define IOLog(...) ((void)0)
'''
s=prefix+''.join(line+'\n' for line in a.splitlines() if line.startswith('#define MINISURF_MAX_ALLOC') or line.startswith('#define MINISURF_ROW_ALIGN'))
if '#define MINISURF_ROW_ALIGN' not in s:
 h=(p.parent/'v220-unified/build-tree/.cache/xnu-work/iokit/Kernel/MiniIOSurface.h').read_text()
 s+='\n'.join(l for l in h.splitlines() if l.startswith('#define MINISURF') and ('ROW_ALIGN' in l or 'MAX_ALLOC' in l))+'\n'
def section(text,first,last): return text[text.index(first):text.index(last,text.index(first))]
s+=section(a,'static uint32_t\nalignUp','/* 22H374')
for side in ['base','candidate']:
 text=(p/side/'MiniIOSurface.cpp').read_text()
 s+='namespace '+side+' {\n'+section(text,('struct MiniPackedFormat' if side=='candidate' else 'static uint32_t\ndefaultBytesPerElement'),'/*\n * Two-plane')+'''
Surface *layout(Surface *s,Props *props,uint32_t format,uint32_t bpe,uint32_t width,uint32_t height,uint32_t offset=0){
 uint32_t planeCount=0,bpr=0,ew=1,eh=1,alloc=0;uint64_t needed=0;
'''+section(text,'\tif (bpe == 0) {','\tif (wrapped == NULL)')+'s->alloc=alloc;return s;}\n}\n'
s=s.replace('uint32_t planeCount=0,bpr=0,ew=1,eh=1,alloc=0;uint64_t needed=0;\n\tif (bpe == 0) {\n\t\tbpe = planeCount ? s->planes[0].bytesPerElement : defaultBytesPerElement(format, &inferredSlot);', 'uint32_t planeCount=0,bpr=0,ew=1,eh=1,alloc=0;uint64_t needed=0; unsigned inferredSlot=kPackedFormatCount;\n\tif (bpe == 0) {\n\t\tbpe = planeCount ? s->planes[0].bytesPerElement : defaultBytesPerElement(format, &inferredSlot);')
s+=(p/'tests/main.inc').read_text()
f=p/'build/test.mm';f.write_text(s)
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-Os',str(f),'-framework','CoreVideo','-framework','IOSurface','-framework','CoreFoundation','-o',str(p/'build/test')],check=True)
subprocess.run([str(p/'build/test')],check=True)
