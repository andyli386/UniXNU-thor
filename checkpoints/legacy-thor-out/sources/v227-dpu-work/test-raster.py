from pathlib import Path
import subprocess
w = Path(__file__).resolve().parent
s = (w / 'MiniIOMobileFramebuffer.cpp').read_text()
def extract(start, end):
    off = s.index(start)
    return s[off:s.index(end,off)+len(end)]
can=extract('static bool\ncanDrawLinearBGRA','\n}')
row=extract('struct RowJob {','\n};')
draw=extract('bool\nIOMobileFramebuffer::drawLayer(', '\n}')
header=r'''
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <climits>
using std::array;
#define FOURCC(a,b,c,d) (uint32_t(a)<<24|uint32_t(b)<<16|uint32_t(c)<<8|uint32_t(d))
#define IOLog(...) ((void)0)
#define IONew(type,count) new type[count]
#define IODelete(arr,type,count) delete[] (arr)
constexpr bool XNU_PONG_ADRENO_PLATFORM_HOST=false;
struct minisurf_result {
  uint32_t pixelFormat=FOURCC('B','G','R','A'), planeCount=0,bytesPerElement=4,elementWidth=1,elementHeight=1,width=8,height=8,bytesPerRow=32,offset=0,allocSize=256;
};
struct MiniIOSurface {
  minisurf_result info;
  unsigned char data[256]={};
  unsigned char *kpixels=data;
  uint8_t *pixels(){return kpixels;}
};
int gFilter=0;
bool pongNearestThreeToTwo(bool,bool,int,int,int,int){return false;}
int64_t sample_at(int32_t x,int32_t w,int32_t dst){return int64_t(x)*w*256/dst;}
void IOLockLock(void*){} void IOLockUnlock(void*){} void IOLockWakeup(void*,void*,bool){}
void IOLockSleep(void*,void*,int){assert(false);}
constexpr int THREAD_UNINT=0;
'''
cls=r'''
struct IOMobileFramebuffer {
  uint32_t fWidth=8,fHeight=8,fPanelWidth=8,fPanelHeight=8,fBlendRowSize=0, fThreads=1,fHelpersStarted=0;
  bool fDiff=false;
  uint32_t *fBlendRow=nullptr,*fHelperBlend[7]={},fColumn[32]={};uint16_t fColumnWeight[32]={};
  void *fHelperLock=nullptr; RowJob *fHelperJob=nullptr;
  int32_t fHelperNextRow=0,fHelperEndRow=0;
  unsigned fHelperGeneration=0,fHelpersBusy=0,drawn=0,started=0;
  void beginGraphics(){++started;}
  void drawRows(RowJob *job,int32_t y0,int32_t y1,uint32_t*){drawn+=(y1-y0)*(job->cx1-job->cx0);}
  void drawClaimedRows(RowJob *job,uint32_t* b){drawRows(job,fHelperNextRow,fHelperEndRow,b);}
  bool drawLayer(MiniIOSurface *,const int32_t*,const int32_t*);
};
'''
tail=r'''
int main(){
 int cases=0;
 for(unsigned mode=0; mode<4; ++mode) {
  for(int x=-9;x<=9;x++) for(int y=-9;y<=9;y++) for(int side : {1,4,8}){
    IOMobileFramebuffer d;
    d.fThreads=mode==0?1:4; d.fHelpersStarted=mode==2?3:0; d.fDiff=mode==3;
    MiniIOSurface surf; int s[]={0,0,side,side},dst[]={x,y,side,side};
    unsigned expect=std::max(0,std::min(8,x+side)-std::max(0,x))*std::max(0,std::min(8,y+side)-std::max(0,y));
    bool actual=d.drawLayer(&surf,s,dst); assert(actual==(expect!=0));assert(d.drawn==expect);cases++;
  }
 }
 for(int i=0;i<15;i++) {
   IOMobileFramebuffer d; MiniIOSurface surf;
   int src[]={0,0,8,8}, dst[]={0,0,8,8};
   switch(i) {
     case 0: surf.info.pixelFormat=0;break;case 1: surf.info.planeCount=1;break;case 2:surf.info.bytesPerElement=0;break;
     case 3:surf.info.elementWidth=4;break;case 4:surf.info.elementHeight=4;break;
     case 5:surf.info.bytesPerRow=31;break;case 6:surf.info.allocSize=255;break;case 7:surf.info.offset=257;break;
     case 8:surf.kpixels=nullptr;break;case 9:src[0]=-1;break;case 10:src[1]=-1;break;case 11:src[0]=1;break;case 12:src[1]=1;break;
     case 13:d.fWidth=0;break;case 14:dst[0]=INT32_MAX;break;
   }
   assert(!d.drawLayer(&surf,src,dst));assert(d.drawn==0);cases++;
 }
 std::printf("PASS %d actual production drawLayer/canDrawLinearBGRA geometry, format, clipping and scheduler-dispatch cases\n",cases);
}
'''
(w/'test-raster.cpp').write_text('\n'.join((header,can,row,cls,draw,tail)))
for name,flags in [('normal',[]),('asan-ubsan',['-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
    binary=w/('test-'+name)
    subprocess.run(['clang++','-std=c++17','-O1',*flags,str(w/'test-raster.cpp'),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
