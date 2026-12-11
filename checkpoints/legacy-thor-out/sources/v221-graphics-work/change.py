from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
f=p.parent/'v214-unified/prepare/metal/NativeBridgeMetalFrontend.mm'
source=f.read_text();s=source
def replace(a,b):
    global s
    assert s.count(a)==1
    s=s.replace(a,b)
replace('@property(nonatomic) IOSurfaceRef surface;','@property(nonatomic) IOSurfaceRef surface;\n@property(nonatomic) NSUInteger surfacePlane;')
replace('- (NSUInteger)iosurfacePlane {return 0;}','- (NSUInteger)iosurfacePlane {return _surfacePlane;}')
replace('if(_surface)view.surface=(IOSurfaceRef)CFRetain(_surface);','if(_surface){view.surface=(IOSurfaceRef)CFRetain(_surface);view.surfacePlane=_surfacePlane;}')
replace('gSurfaceTextures++;texture.surface=(IOSurfaceRef)CFRetain(surface);return (id<MTLTexture>)texture;', 'gSurfaceTextures++;texture.surface=(IOSurfaceRef)CFRetain(surface);texture.surfacePlane=plane;return (id<MTLTexture>)texture;')
(p/f.name).write_text(s)
(p/'v221-metal-iosurface-plane.patch').write_text(''.join(difflib.unified_diff(source.splitlines(True),s.splitlines(True),fromfile='a/'+f.name,tofile='b/'+f.name)))
