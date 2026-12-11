from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
for tag,src in [('control',p.parent/'v214-unified/prepare/metal/NativeBridgeMetalFrontend.mm'),('candidate',p/'NativeBridgeMetalFrontend.mm')]:
    s=src.read_text();t=(p/'plane-test.mm.in').read_text()
    t=t.replace('SURFACEPLANE','@property(nonatomic) NSUInteger surfacePlane;' if '@property(nonatomic) NSUInteger surfacePlane;' in s else '')
    for key,pat in [('GETTER','- (NSUInteger)iosurfacePlane {'),('VIEW','- (id<MTLTexture>)view:(NmbTexture *)handle {'),('IMPORT','- (id<MTLTexture>)newTextureWithDescriptor:(MTLTextureDescriptor *)d iosurface:')]:
        start=s.index(pat)
        if key=='GETTER':end=s.index('\n',start)
        else:end=s.index('\n}',start)+2
        t=t.replace(key,s[start:end])
    out=p/(tag+'-plane-test.mm');out.write_text(t)
    prog=p/(tag+'-plane-test')
    subprocess.run(['xcrun','clang++','-std=c++17','-fobjc-arc','-framework','Foundation','-framework','Metal','-framework','CoreVideo','-framework','IOSurface',str(out),'-o',str(prog)],check=True)
    subprocess.run([str(prog),'fixed' if tag=='candidate' else 'baseline'],check=True)
