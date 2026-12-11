
#include <cstdint>
#include <cstdio>
#include <cstdlib>
using u32 = uint32_t;
using u64 = uint64_t;
struct Buffer {struct {u32 width, height;} info; bool linear;};
bool canDrawLinearBGRA(const Buffer *b) {return b && b->linear;}
u64 micros(u64 t) {return t;}
struct Mode {
 bool cadence, native, memlog, cpu, queue, desktop, gpu, burst;
 int layers;
};
struct Frame { int rect[4]; bool linear; u32 bufferWidth,bufferHeight; };
struct Result {bool visible,receipt,fingerprint;};
Result v201(Mode m,Frame geom,u32 fSwapsShown,u64 drawn,u64 sampledTouch,u32& normalBudget,u32& burstBudget,u64* last=nullptr) {
const bool fThorRetainedCadence=m.cadence,nativeThorWorkspace=m.native,frameLog=m.memlog;
bool fThorNativeCpuCopy=m.cpu,fThorFrameReceiptQueue=m.queue,desktop=m.desktop,gpuFrame=m.gpu,traceWindow=m.burst;
u64 localLast=0; u64& fThorLastCpuFrameReceipt=last?*last:localLast;
u32& gBurstFrameReceipts=burstBudget; u32& gCadenceFrameReceipts=normalBudget;
u32 fPanelWidth=1440,fPanelHeight=3200;
Buffer b{{geom.bufferWidth,geom.bufferHeight},geom.linear}; Buffer* base=&b;
auto source=geom.rect, destination=geom.rect; int layers=m.layers;
const bool fThorObserveFrames = fThorRetainedCadence;
const bool sampleFrame = traceWindow || fSwapsShown % 4 == 0;
	uint32_t *const traceBudget = traceWindow ? &gBurstFrameReceipts : &gCadenceFrameReceipts;
	const uint32_t traceLimit = traceWindow ? 1536 : 2048;
	const bool cadenceReceipt = sampleFrame && fThorRetainedCadence && desktop && layers && !gpuFrame &&
	    (traceWindow || (sampledTouch && sampledTouch <= drawn &&
	        micros(drawn - sampledTouch) <= 90000)) &&
	    __atomic_load_n(traceBudget, __ATOMIC_RELAXED) < traceLimit &&
	    __atomic_fetch_add(traceBudget, 1, __ATOMIC_RELAXED) < traceLimit;
	// The full-screen 1:1 copy preserves RGB and only sets the alpha byte.
	// The display reader keeps this source stable until show() returns.
	const bool exactNativeSample = cadenceReceipt && fThorNativeCpuCopy && layers == 1 &&
	    canDrawLinearBGRA(base) && base->info.width >= fPanelWidth && base->info.height >= fPanelHeight &&
	    !source[0] && !source[1] && !destination[0] && !destination[1] &&
	    source[2] == (int32_t) fPanelWidth && source[3] == (int32_t) fPanelHeight &&
	    destination[2] == (int32_t) fPanelWidth && destination[3] == (int32_t) fPanelHeight;
	
return {fThorObserveFrames,cadenceReceipt,exactNativeSample};
}
Result candidate(Mode m,Frame geom,u32 fSwapsShown,u64 drawn,u64 sampledTouch,u32& normalBudget,u32& burstBudget,u64* last=nullptr) {
const bool fThorRetainedCadence=m.cadence,nativeThorWorkspace=m.native,frameLog=m.memlog;
bool fThorNativeCpuCopy=m.cpu,fThorFrameReceiptQueue=m.queue,desktop=m.desktop,gpuFrame=m.gpu,traceWindow=m.burst;
u64 localLast=0; u64& fThorLastCpuFrameReceipt=last?*last:localLast;
u32& gBurstFrameReceipts=burstBudget; u32& gCadenceFrameReceipts=normalBudget;
u32 fPanelWidth=1440,fPanelHeight=3200;
Buffer b{{geom.bufferWidth,geom.bufferHeight},geom.linear}; Buffer* base=&b;
auto source=geom.rect, destination=geom.rect; int layers=m.layers;
const bool fThorObserveFrames = fThorRetainedCadence || (nativeThorWorkspace && frameLog);
const bool sampleFrame = traceWindow || fSwapsShown % 4 == 0;
	uint32_t *const traceBudget = traceWindow ? &gBurstFrameReceipts : &gCadenceFrameReceipts;
	const uint32_t traceLimit = traceWindow ? 1536 : 2048;
	// Software control: sample only recent input with the bounded async queue.
	const bool nativeCpuSample = fThorObserveFrames && fThorNativeCpuCopy && layers == 1 && fThorFrameReceiptQueue;
	const auto recentFrameTouch = [&]() {
		return sampledTouch && sampledTouch <= drawn && micros(drawn - sampledTouch) <= 90000;
	};
	const bool budgetedReceipt = sampleFrame && (fThorRetainedCadence || nativeCpuSample) && desktop && layers && !gpuFrame &&
	    (traceWindow || recentFrameTouch()) &&
	    __atomic_load_n(traceBudget, __ATOMIC_RELAXED) < traceLimit &&
	    __atomic_fetch_add(traceBudget, 1, __ATOMIC_RELAXED) < traceLimit;
	// Retain content evidence on long swipe runs after the boot's detailed budget.
	// One presenter owns the timestamp under fLock. Idle and inexact frames
	// neither reserve a slot nor generate a sparse receipt.
	const bool sparseCpuReceipt = !fThorRetainedCadence && !budgetedReceipt && !traceWindow &&
	    sampleFrame && nativeCpuSample && desktop && !gpuFrame && recentFrameTouch() &&
	    __atomic_load_n(&gCadenceFrameReceipts, __ATOMIC_RELAXED) >= traceLimit &&
	    (!fThorLastCpuFrameReceipt || (drawn >= fThorLastCpuFrameReceipt &&
	        micros(drawn - fThorLastCpuFrameReceipt) >= 1000000));
	// The full-screen 1:1 copy preserves RGB and only sets the alpha byte.
	// The display reader keeps this source stable until show() returns.
	const bool exactNativeSample = (budgetedReceipt || sparseCpuReceipt) && fThorNativeCpuCopy && layers == 1 &&
	    canDrawLinearBGRA(base) && base->info.width >= fPanelWidth && base->info.height >= fPanelHeight &&
	    !source[0] && !source[1] && !destination[0] && !destination[1] &&
	    source[2] == (int32_t) fPanelWidth && source[3] == (int32_t) fPanelHeight &&
	    destination[2] == (int32_t) fPanelWidth && destination[3] == (int32_t) fPanelHeight;
	const bool cadenceReceipt = budgetedReceipt || (sparseCpuReceipt && exactNativeSample);
	if (!fThorRetainedCadence && nativeCpuSample && cadenceReceipt) {
		fThorLastCpuFrameReceipt = drawn;
	}
	
return {fThorObserveFrames,cadenceReceipt,exactNativeSample};
}

int main() {
 Frame good{{0,0,1440,3200},true,1440,3200};
 Mode a{true,true,true,false,true,true,false,false,1}, b{false,true,true,true,true,true,false,false,1};
 u32 z=0,n=0; unsigned checks=0;
 auto ck=[&](bool b){++checks;if(!b){std::fprintf(stderr,"failure at check %u\n",checks);std::exit(1);}};
 // Make sure all of A's earlier eligibility and budget behavior survives.
 for(unsigned mask=0;mask<128;mask++){
  a.cpu=mask&1;a.queue=mask&2;a.desktop=mask&4;a.gpu=mask&8;a.burst=mask&16;a.layers=(mask&32)?1:3;
  auto frame=good;frame.rect[0]=(mask&64)?1:0;
  for(int i=0;i<10;i++) {
   u32 ab=0,ac=0,bb=0,bc=0;
   auto old=v201(a,frame,i,100000,100,ab,ac), cur=candidate(a,frame,i,100000,100,bb,bc);
   ck(old.visible==cur.visible&&old.receipt==cur.receipt&&old.fingerprint==cur.fingerprint&&ab==bb&&ac==bc);
  }
 }
 auto checkB=[&](Mode m,Frame f,unsigned frame,u64 drawn,u64 touch,u32 budget,bool vis,bool rec,bool finger){
  u64 last=drawn; auto r=candidate(m,f,frame,drawn,touch,budget,z,&last);
  ck(r.visible==vis&&r.receipt==rec&&r.fingerprint==finger);
 };
 checkB(b,good,4,90010,10,0,true,true,true);
 checkB(b,good,5,90010,10,0,true,false,false);
 checkB(b,good,4,90011,10,0,true,false,false);
 checkB(b,good,4,9,10,0,true,false,false);
 checkB(b,good,4,90010,0,0,true,false,false);
 checkB(b,good,4,90010,10,2048,true,false,false);
 Mode m=b;m.memlog=false;checkB(m,good,4,90010,10,0,false,false,false);
 m=b;m.native=false;checkB(m,good,4,90010,10,0,false,false,false);
 m=b;m.queue=false;checkB(m,good,4,90010,10,0,true,false,false);
 m=b;m.cpu=false;checkB(m,good,4,90010,10,0,true,false,false);
 m=b;m.desktop=false;checkB(m,good,4,90010,10,0,true,false,false);
 m=b;m.gpu=true;checkB(m,good,4,90010,10,0,true,false,false);
 m=b;m.layers=3;checkB(m,good,4,90010,10,0,true,false,false);
 Frame f=good;f.linear=false;checkB(b,f,4,90010,10,0,true,true,false);
 f=good;f.rect[0]=1;checkB(b,f,4,90010,10,0,true,true,false);
 f=good;f.rect[2]=1280;checkB(b,f,4,90010,10,0,true,true,false);
 f=good;f.bufferWidth=1400;checkB(b,f,4,90010,10,0,true,true,false);
 unsigned count=0; u64 last=0;
 for(unsigned i=0;i<10000;i++) {auto r=candidate(b,good,i,100000,100000,n,z,&last);count+=r.fingerprint;}
 ck(count==2048&&n==2048&&z==0&&last==100000);
 count=0; u64 previous=last;
 for(unsigned i=0;i<36000;i++) {
  u64 now=100000+(u64)i*1000000/120;
  auto r=candidate(b,good,i,now,now,n,z,&last);
  if(r.fingerprint){ck(now-previous>=1000000&&r.receipt&&last==now);previous=now;count++;}
 }
 ck(count==299&&n==2048&&z==0);
 const u64 after=last;
 for(unsigned i=0;i<10000;i++){
  u64 now=after+1100000+i*10000;
  auto r=candidate(b,good,i,now,after,n,z,&last);
  ck(!r.receipt&&!r.fingerprint&&last==after);
 }
 auto at=[&](Mode mode,Frame surface,u64 now,bool want) {
  auto r=candidate(mode,surface,4,now,now,n,z,&last);
  ck(r.receipt==want&&r.fingerprint==want);
 };
 u64 time=after+120000000;
 m=b;m.desktop=false;at(m,good,time,false);
 m=b;m.queue=false;at(m,good,time,false);
 m=b;m.gpu=true;at(m,good,time,false);
 m=b;m.layers=3;at(m,good,time,false);
 m=b;m.burst=true; m.desktop=false;at(m,good,time,false);
 m=b;m.memlog=false;at(m,good,time,false);
 f=good;f.linear=false;at(b,f,time,false);
 f=good;f.rect[0]=1;at(b,f,time,false);
 ck(last==after);
 at(b,good,time,true); at(b,good,time+999999,false); at(b,good,time+1000000,true);
 ck(n==2048&&z==0&&last==time+1000000);
 m=b;m.cadence=true; at(m,good,time+10000000,false);
 std::printf("Sparse CPU control: %u samples over five further minutes at 120 fps; 0 during 10000 idle frames; resumed after inactivity.\n", count);
 std::printf("%u source-expression regression checks passed; first-window software fingerprints 2048/10000; sustain %u; burst %u.\n",checks,count,z);
}
