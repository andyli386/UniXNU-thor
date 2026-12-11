#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurface.h>
#include <cstdio>
int main(){@autoreleasepool{
 for(NSNumber *format in @[@(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange),@(kCVPixelFormatType_420YpCbCr8BiPlanarFullRange),@(kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange),@(kCVPixelFormatType_420YpCbCr10BiPlanarFullRange)])for(int mode=0;mode<5;mode++){
  bool wide=([format unsignedIntValue]>>24)=='x';unsigned b=wide?2:1;
  NSMutableDictionary *p0=[@{(id)kIOSurfacePlaneWidth:@(64),(id)kIOSurfacePlaneHeight:@(4),(id)kIOSurfacePlaneBytesPerElement:@(b),(id)kIOSurfacePlaneBytesPerRow:@(64*b),(id)kIOSurfacePlaneOffset:@0,(id)kIOSurfacePlaneSize:@(256*b)} mutableCopy];
  NSMutableDictionary *p1=[@{(id)kIOSurfacePlaneWidth:@32,(id)kIOSurfacePlaneHeight:@2,(id)kIOSurfacePlaneBytesPerElement:@(2*b),(id)kIOSurfacePlaneBytesPerRow:@(64*b),(id)kIOSurfacePlaneOffset:@(256*b),(id)kIOSurfacePlaneSize:@(128*b)} mutableCopy];
  NSMutableDictionary *d=[@{(id)kIOSurfaceWidth:@64,(id)kIOSurfaceHeight:@4,(id)kIOSurfacePixelFormat:format,(id)kIOSurfaceAllocSize:@4096} mutableCopy];
  if(mode==2||mode==3){p1[(id)kIOSurfacePlaneComponentNames]=@[@6,@7];}
  if(mode==2||mode==4){p1[(id)kIOSurfacePlaneComponentBitDepths]=@[@5,@6];}
  if(mode==2){p1[(id)kIOSurfacePlaneComponentBitOffsets]=@[@7,@1];p1[(id)kIOSurfacePlaneComponentRanges]=@[@2,@1];p1[(id)kIOSurfacePlaneComponentTypes]=@[@2,@3];}
  if(mode)d[(id)kIOSurfacePlaneInfo]=@[p0,p1];
  IOSurfaceRef s=IOSurfaceCreate((CFDictionaryRef)d);if(!s){printf("%08x mode%d refused\n",[format unsignedIntValue],mode);continue;}
  printf("%08x mode%d planes=%zu ",[format unsignedIntValue],mode,IOSurfaceGetPlaneCount(s));for(unsigned i=0;i<2;i++){auto n=IOSurfaceGetNumberOfComponentsOfPlane(s,i);printf("p%u n%zu:",i,n);for(unsigned j=0;j<n;j++)printf(" %d/%d/%d/%zu/%zu",(int)IOSurfaceGetNameOfComponentOfPlane(s,i,j),(int)IOSurfaceGetTypeOfComponentOfPlane(s,i,j),(int)IOSurfaceGetRangeOfComponentOfPlane(s,i,j),IOSurfaceGetBitDepthOfComponentOfPlane(s,i,j),IOSurfaceGetBitOffsetOfComponentOfPlane(s,i,j));}puts("");CFRelease(s);
 }
}}
