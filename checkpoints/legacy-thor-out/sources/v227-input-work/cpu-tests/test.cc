
#include "PongCpuPolicy.h"
int main(int argc,char **argv){
 assert(argc==4);scenario=argv[1];board=argv[2];policy=atoi(argv[3]);invalid=sc("invalid");
 unsigned mult[]={0,36,48,56,62,71,81,94,100,110,120,130,145,156,157,157};
 for(auto &r:regs){r[0]=1;r[0xb0/4]=sc("percore");
    for(unsigned i=0;i<sizeof(mult)/sizeof(*mult);i++)
        r[0x100/4+i]=(mult[i]?1u<<30:0)|((i>=14||i==3)?1u:4u)<<16|mult[i];
    if(sc("capped")){r[0x30c/4]=4;r[0x20/4]=100;}
 }
 PongCpuPolicy::start();
 if(worker)try{worker(nullptr,0);assert(false);}catch(End&){}
 for(const auto&sample:samples)printf("%u %u %u %u %u %u\n",sample[0],sample[1],sample[2],sample[3],sample[4],sample[5]);
 for(const auto&s:logs)if(s.rfind("THOR CPU V224: touch_us=",0)==0 || s.rfind("THOR CPU LIMIT V227:",0)==0)fprintf(stderr,"%s",s.c_str());
 if(sc("percore")){
   unsigned first[]={0,4,7},end[]={4,7,8};
   for(unsigned i=0;i<3;i++)for(unsigned c=first[i];c<end[i];c++)
       assert(regs[i][0x320/4+c-first[i]]==pdmem[0x804/4+i]);
 }
 return 0;
}
