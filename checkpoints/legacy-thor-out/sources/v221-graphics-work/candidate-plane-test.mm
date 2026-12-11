#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#include <cassert>
#include <initializer_list>
#include <unistd.h>
#include <cstdio>
using NmbTexture=void;
struct NmbTextureDescriptor {uint64_t format,swizzle,samples,type,usage;};
@class NBBuffer;
@interface NBTexture:NSObject
@property(nonatomic) NmbTexture *handle;
@property(nonatomic) IOSurfaceRef surface;
@property(nonatomic) NSUInteger surfacePlane;
@property(nonatomic) NmbTextureDescriptor descriptor;
@property(nonatomic,strong) NBBuffer *buffer;
@property(nonatomic) NSUInteger offset,rowBytes,heapOffset;
@property(nonatomic,strong) id<MTLTexture> parent;
@property(nonatomic,strong) id<MTLHeap> parentHeap;
- (id<MTLTexture>)view:(NmbTexture *)h;
- (NSUInteger)iosurfacePlane;
@end
@interface NBBuffer:NSObject
@end
@implementation NBBuffer
@end
struct Call {size_t plane,offset,row;};
static Call imported;
static unsigned gSurfaceTextures,gSurfacePlanar;
static int marker;
static void nmb_texture_describe(void *,NmbTextureDescriptor *out){*out={};}
static void refuseSurface(unsigned,IOSurfaceRef,MTLTextureDescriptor *,NSUInteger,NSUInteger,NSUInteger){}
static NBBuffer *surfaceBuffer(IOSurfaceRef,void *,size_t){return [NBBuffer new];}
static NBTexture *textureOnBuffer(NBBuffer *b,MTLTextureDescriptor *,NSUInteger o,NSUInteger r,bool) {
    NBTexture *t=[NBTexture new]; t.handle=&marker; t.buffer=b; t.offset=o; t.rowBytes=r;
    imported={0,o,r};return t;
}
static NBTexture *textureOnSurface(NBBuffer *b,MTLTextureDescriptor *d,IOSurfaceRef,NSUInteger plane,NSUInteger o,NSUInteger r) {
    auto *t=textureOnBuffer(b,d,o,r,true);imported.plane=plane;return t;
}
#define frameEvent(...) ((void)0)
#define NBLOG(...) ((void)0)
@implementation NBTexture
- (NSUInteger)iosurfacePlane {return _surfacePlane;}
- (id<MTLTexture>)view:(NmbTexture *)handle {
 if(!handle){NBLOG(@"native-metal: texture view refused: %@",lastError());return nil;}
 NBTexture *view=[NBTexture new];view.handle=handle;frameEvent(35,(uintptr_t)handle,(uintptr_t)_handle,_descriptor.format,_descriptor.swizzle,_descriptor.samples,_descriptor.type,_descriptor.usage,_surface?IOSurfaceGetPixelFormat(_surface):0);NmbTextureDescriptor descriptor;nmb_texture_describe(handle,&descriptor);view.descriptor=descriptor;
 view.parent=(id<MTLTexture>)self;view.buffer=_buffer;view.offset=_offset;view.rowBytes=_rowBytes;
 view.parentHeap=_parentHeap;view.heapOffset=_heapOffset;
 if(_surface){view.surface=(IOSurfaceRef)CFRetain(_surface);view.surfacePlane=_surfacePlane;}
 return (id<MTLTexture>)view;
}
- (void)dealloc {if (_surface)CFRelease(_surface);}
@end
@interface Device:NSObject
@end
@implementation Device
- (id<MTLTexture>)newTextureWithDescriptor:(MTLTextureDescriptor *)d iosurface:(IOSurfaceRef)surface plane:(NSUInteger)plane {
 // A planar surface (Apple's lossless-compressed BGRA spelling has one plane, video formats two) is imported whole; the texture starts at
 // the plane's own address and rows. Only a plain surface has no planes, and then only plane 0 exists.
 const size_t planes=surface?IOSurfaceGetPlaneCount(surface):0;
 if(!surface || !d || (planes?plane>=planes:plane!=0)){refuseSurface(1,surface,d,plane,0,0);return nil;}
 if(planes)gSurfacePlanar++;
 void *base=IOSurfaceGetBaseAddress(surface);const size_t page=(size_t)getpagesize(),allocation=IOSurfaceGetAllocSize(surface);
 if(!page || (page&(page-1)) || !base || ((uintptr_t)base&(page-1)) || !allocation || allocation>SIZE_MAX-(page-1)){refuseSurface(2,surface,d,plane,(uintptr_t)base,0);return nil;}
 const uintptr_t start=planes?(uintptr_t)IOSurfaceGetBaseAddressOfPlane(surface,plane):(uintptr_t)base;
 const size_t row=planes?IOSurfaceGetBytesPerRowOfPlane(surface,plane):IOSurfaceGetBytesPerRow(surface);
 if(start<(uintptr_t)base || start-(uintptr_t)base>=allocation || !row){refuseSurface(3,surface,d,plane,start-(uintptr_t)base,row);return nil;}
 const size_t bytes=(allocation+page-1)&~(page-1);
 NBBuffer *buffer=surfaceBuffer(surface,base,bytes);if(!buffer){refuseSurface(4,surface,d,plane,start-(uintptr_t)base,row);return nil;}
 NBTexture *texture=planes>=2?textureOnSurface(buffer,d,surface,plane,start-(uintptr_t)base,row):textureOnBuffer(buffer,d,start-(uintptr_t)base,row,true);
 if(!texture){refuseSurface(5,surface,d,plane,start-(uintptr_t)base,row);return nil;}
 frameEvent(49,(uintptr_t)texture.handle,d.sampleCount,texture.descriptor.samples,d.pixelFormat,texture.descriptor.format,d.width,d.height,packedSwizzle(d.swizzle),plane);
 gSurfaceTextures++;texture.surface=(IOSurfaceRef)CFRetain(surface);texture.surfacePlane=plane;return (id<MTLTexture>)texture;
}
@end
static void check(CVPixelBufferRef buf,size_t plane,MTLPixelFormat fmt,bool fixed) {
    IOSurfaceRef surf=CVPixelBufferGetIOSurface(buf); assert(surf);
    size_t n=IOSurfaceGetPlaneCount(surf);
    MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:n?IOSurfaceGetWidthOfPlane(surf,plane):IOSurfaceGetWidth(surf) height:n?IOSurfaceGetHeightOfPlane(surf,plane):IOSurfaceGetHeight(surf) mipmapped:NO];
    auto t=(NBTexture*)[[Device new] newTextureWithDescriptor:d iosurface:surf plane:plane];
    assert(t!=nil && t.surface==surf && imported.plane==plane);
    auto view=(NBTexture *)[t view:&marker], nested=(NBTexture *)[view view:&marker];
    for(NBTexture *target in @[t,view,nested]){
        assert(target.surface==surf);
        assert(target.iosurfacePlane==(fixed?plane:0));
        assert(target.rowBytes==imported.row && target.offset==imported.offset);
    }
    assert(imported.row==(n?IOSurfaceGetBytesPerRowOfPlane(surf,plane):IOSurfaceGetBytesPerRow(surf)));
    uintptr_t mapped=(uintptr_t)IOSurfaceGetBaseAddress(surf);
    assert(mapped+imported.offset==(n?(uintptr_t)IOSurfaceGetBaseAddressOfPlane(surf,plane):mapped));
    const uintptr_t reported=n?(uintptr_t)IOSurfaceGetBaseAddressOfPlane(surf,t.iosurfacePlane):mapped;
    if (plane) assert((reported==mapped+imported.offset)==fixed);
    else assert(reported==mapped+imported.offset);
    printf("system-created %zu-plane surface requested=%zu reported=%zu view=%zu nested=%zu row=%zu offset=%zu lookup_matches=%u\n",n,plane,t.iosurfacePlane,view.iosurfacePlane,nested.iosurfacePlane,imported.row,imported.offset,reported==mapped+imported.offset);
    assert([[Device new] newTextureWithDescriptor:d iosurface:surf plane:n?n:1]==nil);
}
int main(int argc,char **argv) { @autoreleasepool {
    bool fixed=argc>1 && !strcmp(argv[1],"fixed");
    NSDictionary *a=@{(__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey:@{}};
    for(OSType type:{kCVPixelFormatType_32BGRA,kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange}) {
        CVPixelBufferRef b=nullptr;
        assert(CVPixelBufferCreate(nullptr,128,96,type,(__bridge CFDictionaryRef)a,&b)==kCVReturnSuccess && b);
        check(b,0,type==kCVPixelFormatType_32BGRA?MTLPixelFormatBGRA8Unorm:MTLPixelFormatR8Unorm,fixed);
        if(type!=kCVPixelFormatType_32BGRA)check(b,1,MTLPixelFormatRG8Unorm,fixed);
        CVPixelBufferRelease(b);
    }
    auto ordinary=[NBTexture new]; assert(!ordinary.surface && ordinary.iosurfacePlane==0);
} }
