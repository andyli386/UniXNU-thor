#include "PongCpuPolicy.h"
#include <cassert>
#include <vector>
int requested;
extern "C" uint64_t pong_cpu_idle_mach(unsigned c){return idle[c];}
static std::vector<std::array<unsigned,3>> seen;
static void IOSleep(unsigned ms) {
 if(ms==3000)return;
 assert(((requested==-1||requested==2)&&ms==500)||(requested==1&&ms==32));
 std::array<unsigned,3> v;
 for(unsigned i=0;i<3;i++){
   v[i]=regs[i][0x320/4];
   assert(regs[3][0x804/4+i]==v[i]);
 }
 seen.push_back(v);
 if(++sample==16)throw std::runtime_error("finished bounded observation");
 if(requested==1) {
  tick+=ms*1000;
  for(unsigned c=0;c<8;c++) {
    // Four quiet samples, then demand on Prime only. After step ten LMh caps Prime.
    if(c!=7 || sample<=4) idle[c]+=ms*1000;
  }
  if(sample==10) {regs[2][0x30c/4]=4;regs[2][0x20/4]=32;}
 } else if(sample==2) { regs[2][0x320/4]=0; }
}
int main(int argc,char**argv){
 assert(argc==2);requested=atoi(argv[1]);
 for(unsigned i=0;i<3;i++){
   uint32_t *r=regs[i];r[0]=1;r[0x320/4]=3;regs[3][0x804/4+i]=3;
   r[0x100/4]=4u<<16;
   for(unsigned j=1;j<=4;j++){
     const unsigned fields[]={0,32,64,90,90};
     r[0x100/4+j]=(1u<<30)|(4u<<16)|fields[j];
   }
 }
 try{PongCpuPolicy::start();}catch(const std::runtime_error&){}
 if(requested==0||requested==3) {assert(seen.empty());return 0;}
 assert(seen.size()==16);
 if(requested==-1||requested==2) {
   for(auto v:seen)for(unsigned e:v)assert(e==3);
 } else {
   assert((seen[0]==std::array<unsigned,3>{3,3,3}));
   assert((seen[3]==std::array<unsigned,3>{3,3,3}));
   assert((seen[4]==std::array<unsigned,3>{0,0,0}));
   assert((seen[5]==std::array<unsigned,3>{0,0,1}));
   assert((seen[6]==std::array<unsigned,3>{0,0,2}));
   assert((seen[7]==std::array<unsigned,3>{0,0,3}));
   assert((seen[13]==std::array<unsigned,3>{0,0,1}));
   assert(regs[2][0x30c/4]==4&&regs[2][0x20/4]==32);
 }
 std::printf("policy=%d observations=%zu final=%u/%u/%u\n",requested,seen.size(),seen.back()[0],seen.back()[1],seen.back()[2]);
}
