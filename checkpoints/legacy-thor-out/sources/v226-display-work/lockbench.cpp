#include <arm_neon.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <mutex>
#include <random>
#include <thread>
#include <vector>
using Clock=std::chrono::steady_clock;
using U=uint32_t;
#include "rows.inc"
static int grain(int remaining,int mode) {
  int n=256;
  if(mode==1 && remaining<=1536) n=remaining>640?128:(remaining>256?64:32);
  if(mode==2) n=128;
  if(mode==3) n=remaining>512?160:32;
  return std::min(remaining,n);
}
struct Pool {
 const U *src=nullptr; U *dst=nullptr; int stride=0,next=0,gen=0,active=0,started=0,mode=0;
 bool stop=false;
 std::mutex mu;std::condition_variable wake,done;std::thread workers[3];
 Pool(){for(auto& w:workers)w=std::thread([this]{loop();});std::unique_lock l(mu);done.wait(l,[&]{return started==3;});}
 ~Pool(){{std::lock_guard l(mu);stop=true;wake.notify_all();}for(auto& w:workers)w.join();}
 void claim(std::unique_lock<std::mutex>& l) {
  if (mode) {
   const int step=mode==1?256:(mode==2?128:64);
   l.unlock();
   for(;;) {int first=__atomic_fetch_add(&next,step,__ATOMIC_RELAXED);if(first>=3200)break;
    int last=std::min(first+step,3200);
    for(int y=first;y<last;y++)drawThorNativeRow(src+y*stride,dst+y*1440);
   }
   l.lock();return;
  }
  while(next<3200){int first=next,last=first+grain(3200-first,mode);next=last;l.unlock();
   for(int y=first;y<last;y++)drawThorNativeRow(src+y*stride,dst+y*1440);
   l.lock();}
 }
 void loop(){std::unique_lock l(mu);int seen=gen;started++;done.notify_all();for(;;){
   wake.wait(l,[&]{return stop||seen!=gen;});if(stop)return;seen=gen;if(__atomic_load_n(&next,__ATOMIC_RELAXED)>=3200)continue;
   ++active;claim(l);if(!--active)done.notify_one();
 }}
 void run(const U*s,U*d,int pitch,int strategy){std::unique_lock l(mu);src=s;dst=d;stride=pitch;mode=strategy;next=0;gen++;
   wake.notify_all();claim(l);done.wait(l,[&]{return !active;});}
};
int main(int argc,char**argv) {
 const int rounds=argc>1?atoi(argv[1]):112;
 std::vector<U> src(3*1472*3200+32),dst(1440*3200+32,0xa5cceedd),expected(dst);
 std::mt19937 rnd{123};for(auto& p:src)p=rnd();
 Pool pool;std::array<std::vector<double>,4> stats[2];
 for(int k=0;k<rounds;k++){
  int pitch= k%2?1440:1472; auto*s=src.data()+16+(k%3)*1472*3200;
  for(int y=0;y<3200;y++)for(int x=0;x<1440;x++)expected[16+y*1440+x]=s[y*pitch+x]|0xff000000;
  std::array<int,4> order={0,1,2,3};std::shuffle(order.begin(),order.end(),rnd);
  for(auto mode:order){auto a=Clock::now();pool.run(s,dst.data()+16,pitch,mode);auto b=Clock::now();
   if(memcmp(dst.data(),expected.data(),dst.size()*sizeof(U)))return 4;
   if(k>=12)stats[k%2][mode].push_back(std::chrono::duration<double,std::micro>(b-a).count());}
 }
 for(int p=0;p<2;p++)for(int i=0;i<4;i++){auto& s=stats[p][i];std::sort(s.begin(),s.end());printf("pitch=%d mode=%d n=%zu p50=%.1f p90=%.1f p95=%.1f\n",p?5760:5888,i,s.size(),s[s.size()/2],s[s.size()*9/10],s[s.size()*95/100]);}
}
