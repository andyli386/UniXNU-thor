// One scenario per process: the policy keeps process-lifetime statics.
#include "mock.h"
#include "PongCpuPolicy.h"
static bool heavy(unsigned t,unsigned c){return c>=4 && t>=300 && t<900;}
static bool heavyPrime(unsigned t,unsigned c){return c==7 && t>=300;}
static bool lightUI2(unsigned t,unsigned c){return c==7 && t>=260 && (t%8)<2;}            // 25% of one core
static bool lightUI2late(unsigned t,unsigned c){return c==7 && t>=260 && t<1250 && (t%8)<2;}
static bool none(unsigned,unsigned){return false;}
static int failures=0;
static void expect(bool ok,const char *what){if(!ok){failures++;printf("  FAIL %s\n",what);}else printf("  ok   %s\n",what);}
static void run(){PongCpuPolicy::start();try{worker(nullptr,0);assert(false);}catch(End&){}}
static void dump(){for(auto &s:samples)printf("   t=%u dt=%u rows=%u/%u/%u status=%u\n",s[0],s[1],s[2],s[3],s[4],s[5]);}
int main(int argc,char **argv){
 assert(argc==3);policy=atoi(argv[2]);
 // Top non-boost rows of the mock LUT: little 7 (1804.8 MHz), big 11 (2496 MHz), prime 13 (2995.2 MHz).
 switch(argv[1][0]){
 case '1':   // v227's observed state: latched status bit, DOMAIN_STATE equal to the request, saturated clusters
  reset(true);busyAt=heavy;touchesEvery(256,700,8);run();
  {unsigned a=firstSampleAtRow(1,11),b=firstSampleAtRow(2,13);
   printf("  big top row first seen at %u ms, prime at %u ms\n",a,b);
   expect(a<=380 && b<=380,"saturated clusters reach their top rows under a latched status bit");
   expect(row(0)<=2,"idle little cluster is not boosted");}
  break;
 case '2':   // one UI thread using a quarter of the prime core
  reset(true);busyAt=lightUI2;touchesEvery(256,600,8);horizon=1500;run();
  {unsigned b=firstSampleAtRow(2,13),l=lastSampleAtRow(2,13);
   printf("  prime top row from %u ms to %u ms; final row %u\n",b,l,row(2));
   expect(b<=300,"light UI work is boosted within a few 8 ms samples");
   expect(l>=880,"boost lasts while the cluster has work");
   expect(row(2)<13,"cluster steps down again once the work stops");
   expect(row(1)==0,"cluster with no load is never boosted");}
  break;
 case '3':   // quarter-core UI work that continues past the 600 ms window
  reset(true);busyAt=lightUI2late;touchesEvery(256,600,8);horizon=1700;run();
  {unsigned l=lastSampleAtRow(2,13);
   printf("  prime top row last seen at %u ms; final row %u\n",l,row(2));
   expect(l>=1180,"boost covers 600 ms after the last touch");
   expect(row(2)<13,"demand policy takes over after the window");}
  break;
 case '4':   // heavy load without any touch keeps the doubling path
  reset(false);busyAt=heavyPrime;run();
  {unsigned b=firstSampleAtRow(2,13);printf("  prime top row first seen at %u ms\n",b);
   expect(b<500,"demand path still doubles to the top row");}
  break;
 case '5':   // idle
  reset(true);busyAt=none;run();
  expect(row(0)==0&&row(1)==0&&row(2)==0,"everything parks on its lowest row");
  break;
 case '6':   // the hardware delivering less than requested
  reset(true);busyAt=heavy;touchesEvery(256,700,8);ceilingRow=3;run();
  {unsigned a=firstSampleAtRow(1,11),b=firstSampleAtRow(2,13);
   expect(a<=380 && b<=380,"request is not pinned by the hardware ceiling row");
   unsigned below=0;
   for(auto &s:logs)if(s.rfind("THOR CPU LIMIT V228:",0)==0){unsigned x,y,z;
       if(sscanf(s.c_str(),"THOR CPU LIMIT V228: touch_us=%*llu n=%*u boosted=%*u/%*u/%*u below=%u/%u/%u",&x,&y,&z)==3)below+=x+y+z;}
   expect(below>0,"below counter reports the samples under the ceiling");}
  break;
 case '7':   // other boards keep the plain demand policy
  board="pong";reset(true);busyAt=lightUI2;touchesEvery(256,600,8);horizon=1500;run();
  expect(firstSampleAtRow(2,13)==~0u,"no boost without the Thor default");
  break;
 default:abort();
 }
 if(getenv("TRACE"))dump();
 for(auto &s:logs)if(getenv("LOGS"))fprintf(stderr,"%s",s.c_str());
 printf(failures?"FAILURES %d\n":"ALL PASS\n",failures);
 return failures?1:0;
}
