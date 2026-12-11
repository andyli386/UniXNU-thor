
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

static bool
canDrawLinearBGRA(const MiniIOSurface * surface)
{
	if (surface == NULL || surface->kpixels == NULL) return false;
	const minisurf_result & info = surface->info;
	if (info.pixelFormat != FOURCC('B', 'G', 'R', 'A') || info.planeCount != 0 ||
	    info.bytesPerElement != 4 || info.elementWidth != 1 || info.elementHeight != 1 ||
	    info.width == 0 || info.height == 0 || info.bytesPerRow < (uint64_t)info.width * 4) return false;
	uint64_t lastRow = (uint64_t)info.width * 4;
	if (info.offset > info.allocSize || lastRow > (uint64_t)info.allocSize - info.offset) return false;
	/* Divide the available span rather than multiplying untrusted geometry
	 * and then adding the offset, which could itself overflow uint64_t. */
	return (uint64_t)(info.height - 1) <=
	       ((uint64_t)info.allocSize - info.offset - lastRow) / info.bytesPerRow;
}
struct RowJob {
	const uint8_t * pixels;
	uint32_t        stride;
	int32_t         sx, sy, sw, sh, px0, py0, px1, py1, cx0, cx1;
	bool            filter, unscaled, nearestThreeToTwo, areaThreeToTwo;
#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)
	bool            thorNativeCopy;
#endif
};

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

bool
IOMobileFramebuffer::drawLayer(MiniIOSurface * s, const int32_t * src, const int32_t * dst)
{
	if (!canDrawLinearBGRA(s)) return false;
	int32_t sx = src[0], sy = src[1], sw = src[2], sh = src[3];
	int32_t dx = dst[0], dy = dst[1], dw = dst[2], dh = dst[3];
	int32_t px0, py0, px1, py1, cx0, cx1;
	bool filter = gFilter != 0;
	RowJob job;

	if (sw <= 0 || sh <= 0) {
		sx = sy = 0;
		sw = (int32_t) s->info.width;
		sh = (int32_t) s->info.height;
	}
	if (dw <= 0 || dh <= 0) {
		dx = dy = 0;
		dw = (int32_t) fWidth;
		dh = (int32_t) fHeight;
	}
	if (sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0 || fWidth == 0 || fHeight == 0 ||
	    sx < 0 || sy < 0 || (uint64_t) sx + (uint32_t) sw > s->info.width ||
	    (uint64_t) sy + (uint32_t) sh > s->info.height) {
		return false;
	}
	/* Preserve the unclipped transform for sampling, without overflowing
	 * 32-bit endpoint additions or narrowing a large off-screen position. */
	int64_t left = (int64_t) dx * fPanelWidth / fWidth;
	int64_t top = (int64_t) dy * fPanelHeight / fHeight;
	int64_t right = ((int64_t) dx + dw) * fPanelWidth / fWidth;
	int64_t bottom = ((int64_t) dy + dh) * fPanelHeight / fHeight;
	if (right <= left || bottom <= top || right <= 0 || bottom <= 0 ||
	    left >= fPanelWidth || top >= fPanelHeight ||
	    left < INT32_MIN || top < INT32_MIN || right > INT32_MAX || bottom > INT32_MAX ||
	    right - left > INT32_MAX || bottom - top > INT32_MAX) {
		return false;
	}
	px0 = (int32_t) left;
	py0 = (int32_t) top;
	px1 = (int32_t) right;
	py1 = (int32_t) bottom;
	cx0 = px0 < 0 ? 0 : px0;
	cx1 = px1 > (int32_t) fPanelWidth ? (int32_t) fPanelWidth : px1;
	int32_t visibleY0 = py0 < 0 ? 0 : py0;
	int32_t visibleY1 = py1 > (int32_t) fPanelHeight ? (int32_t) fPanelHeight : py1;
	if (cx0 >= cx1 || visibleY0 >= visibleY1) return false;
	beginGraphics();
	/* (blending, a row of the picture mixed from two: room for it, for every one who draws rows) */
	if (filter && fBlendRowSize < (uint32_t) sw) {
		uint32_t capacity = (uint32_t) sw;
		uint32_t * row = IONew(uint32_t, capacity);
		uint32_t * helpers[7] = { NULL };
		bool ready = row != NULL;
		for (unsigned i = 0; ready && i + 1 < fThreads; i++) {
			helpers[i] = IONew(uint32_t, capacity);
			ready = helpers[i] != NULL;
		}
		if (ready) {
			if (fBlendRow != NULL) IODelete(fBlendRow, uint32_t, fBlendRowSize);
			for (unsigned i = 0; i < 7; i++) {
				if (fHelperBlend[i] != NULL) IODelete(fHelperBlend[i], uint32_t, fBlendRowSize);
				fHelperBlend[i] = helpers[i];
			}
			fBlendRow = row;
			fBlendRowSize = capacity;
		} else {
			if (row != NULL) IODelete(row, uint32_t, capacity);
			for (unsigned i = 0; i < 7; i++) {
				if (helpers[i] != NULL) IODelete(helpers[i], uint32_t, capacity);
			}
		}
	}
	filter = filter && fBlendRow != NULL && fBlendRowSize >= (uint32_t) sw;
	job.nearestThreeToTwo = pongNearestThreeToTwo(filter, fDiff, sw, px0, px1, fPanelWidth);
	job.areaThreeToTwo = false;
#if XNU_PONG_ADRENO_PLATFORM
	job.areaThreeToTwo = fThorAreaScaling && job.nearestThreeToTwo && sx == 0 && sy == 0 &&
	    sw == 960 && sh == 2133 && px0 == 0 && py0 == 0 && py1 == 3200;
#endif
	if (job.nearestThreeToTwo) {
		static unsigned reported;
		if (!__atomic_load_n(&reported, __ATOMIC_RELAXED) &&
		    !__atomic_exchange_n(&reported, 1u, __ATOMIC_RELAXED)) {
			IOLog("PONG SCANOUT: 3:2 CPU fast path source=%dx%d panel=%ux%u stride=%u panel_stride=%u filter=%s\n",
			    sw, sh, fPanelWidth, fPanelHeight, s->info.bytesPerRow, fRowBytes,
			    job.areaThreeToTwo ? "area" : "nearest");
		}
	}
	job.unscaled = px1 - px0 == sw && py1 - py0 == sh && px0 >= 0 && (uint32_t) px1 <= fPanelWidth;
	/* Work out source columns only for the generic scaling path. */
	if (!job.unscaled && !job.nearestThreeToTwo) {
		for (int32_t x = cx0; x < cx1; x++) {
			if (filter) {
				int64_t at = sample_at(x - px0, sw, px1 - px0);

				fColumn[x] = (uint32_t) (at >> 8);        /* (in the blended row: from sx on) */
				fColumnWeight[x] = (uint16_t) (fColumn[x] + 1 < (uint32_t) sw ? at & 255 : 0);
			} else {
				fColumn[x] = (uint32_t) (sx + (int64_t) (x - px0) * sw / (px1 - px0));
			}
		}
	}
	job.pixels = s->pixels();
	job.stride = s->info.bytesPerRow;
	job.sx = sx;
	job.sy = sy;
	job.sw = sw;
	job.sh = sh;
	job.px0 = px0;
	job.py0 = py0;
	job.px1 = px1;
	job.py1 = py1;
	job.cx0 = cx0;
	job.cx1 = cx1;
	job.filter = filter;
#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)
	job.thorNativeCopy = fThorNativeCpuCopy && job.unscaled && sx == 0 && sy == 0 && px0 == 0 && py0 == 0 &&
	    sw == 1440 && sh == 3200 && fPanelWidth == 1440 && fPanelHeight == 3200 &&
	    (job.stride == 5888 || job.stride == 5760) && fRowBytes == 5760 &&
	    ((reinterpret_cast<uintptr_t>(job.pixels) | reinterpret_cast<uintptr_t>(fBase)) & 15) == 0;
#endif
#if XNU_PONG_ADRENO_PLATFORM
	if (fThorRetainedCadence && job.unscaled && sx == 0 && sy == 0 && px0 == 0 && py0 == 0 &&
	    sw == 1440 && sh == 3200) {
		static unsigned reportedNative;
		if (!__atomic_load_n(&reportedNative, __ATOMIC_RELAXED) &&
		    !__atomic_exchange_n(&reportedNative, 1u, __ATOMIC_RELAXED)) {
			IOLog("PONG SCANOUT: native CPU 1:1 source=%dx%d stride=%u panel_stride=%u\n",
			    sw, sh, s->info.bytesPerRow, fRowBytes);
		}
	}
#endif
	if (fThreads <= 1 || fDiff) {
		drawRows(&job, visibleY0, visibleY1, fBlendRow);
		return true;
	}
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::HelperLock);
#endif
	IOLockLock(fHelperLock);
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::Compose);
#endif
	if (fHelpersStarted + 1 < fThreads) {
		IOLockUnlock(fHelperLock);
		drawRows(&job, visibleY0, visibleY1, fBlendRow);
		return true;
	}
	fHelperJob = &job;
	fHelperNextRow = visibleY0;
	fHelperEndRow = visibleY1;
	++fHelperGeneration;
	IOLockWakeup(fHelperLock, &fHelperGeneration, false);
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::ParallelRows);
#endif
	drawClaimedRows(&job, fBlendRow);
	/* No new helper can join once all ranges have been claimed.
	 * Existing helpers keep the job and its IOSurface reader live. */
	fHelperJob = nullptr;
#if XNU_PONG_ADRENO_PLATFORM
	if (fHelpersBusy != 0) {
		thorPresentStage(ThorPresentPhase::JoinHelpers);
	}
#endif
	while (fHelpersBusy != 0) {
		IOLockSleep(fHelperLock, &fHelpersBusy, THREAD_UNINT);
	}
	IOLockUnlock(fHelperLock);
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::Compose);
#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)
	if (job.thorNativeCopy) {
		static unsigned reportedNativeRows;
		if (!__atomic_load_n(&reportedNativeRows, __ATOMIC_RELAXED) &&
		    !__atomic_exchange_n(&reportedNativeRows, 1u, __ATOMIC_RELAXED)) {
			IOLog("THOR SCANOUT V226: native atomic rows grain=%d threads=%u\n", kThorNativeRowGrain, fThreads);
		}
	} else
#endif
	if (fThorNativeCpuCopy) {
		static unsigned reportedBalancedRows;
		if (!__atomic_load_n(&reportedBalancedRows, __ATOMIC_RELAXED) &&
		    !__atomic_exchange_n(&reportedBalancedRows, 1u, __ATOMIC_RELAXED)) {
			IOLog("PONG SCANOUT: balanced CPU rows grain=%d threads=%u\n", kHelperRowGrain, fThreads);
		}
	}
#endif
	return true;
}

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
