from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
s=(p/'candidate/MiniIOSurface.cpp').read_text();helper=s[s.index('static void\nreadYCbCrComponents'):s.index('static void\ndescribeComponents')]
src='''
#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurface.h>
#include <cassert>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include <cstdio>
#define FOURCC(a,b,c,d) (uint32_t(a)<<24 | uint32_t(b)<<16 | uint32_t(c)<<8 | uint32_t(d))
#define OSDynamicCast(t,v) dynamic_cast<t*>(v)
struct OSObject{virtual ~OSObject()=default;};
struct OSNumber:OSObject{uint64_t n;OSNumber(uint64_t v):n(v){}uint64_t unsigned64BitValue()const{return n;}};
struct OSArray:OSObject{std::vector<std::unique_ptr<OSObject>> a;unsigned getCount(){return a.size();} OSObject *getObject(size_t i){return a.at(i).get();}};
struct OSDictionary {std::map<std::string,std::unique_ptr<OSObject>> m;OSObject*getObject(const char*k){auto i=m.find(k);return i!=m.end()?i->second.get():nullptr;}};
struct minisurf_plane{uint8_t componentCount,componentName[4],componentType[4],componentRange[4],componentBitDepth[4],componentBitOffset[4];};
'''
test=(p/'tests/plane-native.mm').read_text()
test=test[test.index('int main()'):]
helpertest='''
static void comparePlane(NSDictionary *properties,IOSurfaceRef surf,unsigned plane,unsigned format){
 OSDictionary props{};
 for(NSString *key in properties){id array=properties[key];if(![array isKindOfClass:[NSArray class]])continue;auto obj=std::make_unique<OSArray>();for(NSNumber *n in array)obj->a.push_back(std::make_unique<OSNumber>(n.unsignedLongLongValue));props.m[key.UTF8String]=std::move(obj);}
 minisurf_plane p{};readYCbCrComponents(&props,format,&p);assert(p.componentCount==IOSurfaceGetNumberOfComponentsOfPlane(surf,plane));
 for(unsigned i=0;i<p.componentCount;i++)assert(p.componentName[i]==IOSurfaceGetNameOfComponentOfPlane(surf,plane,i)&&p.componentType[i]==IOSurfaceGetTypeOfComponentOfPlane(surf,plane,i)&&p.componentRange[i]==IOSurfaceGetRangeOfComponentOfPlane(surf,plane,i)&&p.componentBitDepth[i]==IOSurfaceGetBitDepthOfComponentOfPlane(surf,plane,i)&&p.componentBitOffset[i]==IOSurfaceGetBitOffsetOfComponentOfPlane(surf,plane,i));
}
'''
test=test.replace('mode<5','mode<6').replace('  if(mode)d','''  if(mode==5){
    p0[(id)kIOSurfacePlaneComponentNames]=@[@5];p1[(id)kIOSurfacePlaneComponentNames]=@[@7,@6];
    NSNumber*bits=wide?@10:@8;NSNumber*range=([format unsignedIntValue]==kCVPixelFormatType_420YpCbCr8BiPlanarFullRange||[format unsignedIntValue]==kCVPixelFormatType_420YpCbCr10BiPlanarFullRange)?@1:@2;
    p0[(id)kIOSurfacePlaneComponentBitDepths]=@[bits];p1[(id)kIOSurfacePlaneComponentBitDepths]=@[bits,bits];p0[(id)kIOSurfacePlaneComponentRanges]=@[range];p1[(id)kIOSurfacePlaneComponentRanges]=@[range,range];
  }
  if(mode)d''').replace('  printf("%08x mode%d planes=', '  if(mode){comparePlane(p0,s,0,[format unsignedIntValue]);comparePlane(p1,s,1,[format unsignedIntValue]);}\n  printf("%08x mode%d planes=')
test=test.replace(' if(!s){',' if(!s){assert(false);')
test=test.replace('}}\n','''  // Legacy unrepresentable entries do not partially change a plane.
  for(unsigned mode=0;mode<6;mode++){OSDictionary props;auto a=std::make_unique<OSArray>();for(unsigned long i=0;i<(mode==1?5:2);i++)a->a.push_back(std::make_unique<OSNumber>(mode==0?256:i+5));props.m["IOSurfacePlaneComponentNames"]=std::move(a);if(mode==2)props.m["IOSurfacePlaneComponentBitDepths"]=std::make_unique<OSNumber>(2);if(mode==3){auto b=std::make_unique<OSArray>();b->a.push_back(std::make_unique<OSNumber>(8));props.m["IOSurfacePlaneComponentBitDepths"]=std::move(b);}minisurf_plane plane{};readYCbCrComponents(mode==4?nullptr:&props,mode==5?'BGRA':'420v',&plane);minisurf_plane blank{};assert(!memcmp(&plane,&blank,sizeof(plane)));}
  puts("40 native explicit plane getter-vector comparisons, including CoreVideo Y+CbCr metadata, and six legacy fallbacks passed.");
}}
''')
f=p/'build/test-planes.mm';f.write_text(src+helper+helpertest+test);dst=p/'build/test-planes'
subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-Os',str(f),'-framework','Foundation','-framework','CoreVideo','-framework','IOSurface','-o',str(dst)],check=True);subprocess.run([str(dst)],check=True)
