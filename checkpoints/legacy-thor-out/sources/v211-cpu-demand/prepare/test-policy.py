from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
driver=Path(__file__).resolve().parents[1]/'device/drivers/ArmCpu'
with TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    for header in ('IOKit/IOLib.h','IOKit/IODeviceMemory.h','kern/thread.h','kern/clock.h','pexpert/pexpert.h'):
        p=tmp/header
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text('#include "mock.h"\n')
    (tmp/'mock.h').write_text(r'''
#pragma once
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <cassert>
#include <cstdarg>
#include <string>
#include <vector>
using namespace std;
using wait_result_t=int;using thread_t=void*;using kern_return_t=int;
constexpr auto THREAD_NULL=nullptr;constexpr auto THREAD_CONTINUE_NULL=nullptr;
constexpr int KERN_SUCCESS=0,kIOMapAnywhere=1,kIOMapInhibitCache=2;
static uint32_t regs[3][1024],pdmem[1024];static uint64_t idle[8],stamp;
static unsigned ticks, fixedChecks;static bool hwClamp, invalid, checkGovernor;
static vector<string> logs;
struct End{};
static int policy=-1;static const char *board="thor";
static bool PE_parse_boot_argn(const char*k,void *v,int n){
 if(!strcmp(k,"arp0")){if(!board)return false;strlcpy((char*)v,board,n);return true;}
 assert(!strcmp(k,"pong_cpu_policy"));if(policy<0)return false;*(unsigned*)v=policy;return true;
}
static void IOLog(const char* f,...){char line[512];va_list a;va_start(a,f);vsnprintf(line,sizeof(line),f,a);va_end(a);logs.emplace_back(line);}
extern "C" uint64_t pong_cpu_idle_mach(unsigned c){return invalid?UINT64_MAX:idle[c];}
static uint64_t mach_absolute_time(){return stamp;}
static void IOSleep(unsigned ms){
 if(ms==3000)return;
 if(ms==500){++fixedChecks;throw End{};}
 assert(ms==32);++ticks;
 if(ticks>=33)throw End{};
 if(checkGovernor && ticks==4)assert(regs[0][0x320/4]==2);
 if(checkGovernor && ticks==5)assert(regs[0][0x320/4]==0);
 if(checkGovernor && ticks==10)assert(regs[0][0x320/4]==1);
 if(checkGovernor && ticks==11)assert(regs[0][0x320/4]==(hwClamp?1:2));
 stamp+=32000;
 if(ticks<=8|| (ticks>=19&&ticks<=25))for(auto &x:idle)x+=32000;
}
struct IOMemoryMap {uint32_t *p;uintptr_t getVirtualAddress(){return (uintptr_t)p;}void release(){};};
struct IODeviceMemory {
 IOMemoryMap m;static IODeviceMemory* withRange(uint64_t base,unsigned len){
 static IODeviceMemory d[4];assert(len==4096);
 if(base==0x17d09000){d[3].m.p=pdmem;return d+3;}
 assert(base>=0x17d91000&&base<=0x17d93000&&(base&4095)==0);unsigned i=(base-0x17d91000)/4096;d[i].m.p=regs[i];return d+i;}
 IOMemoryMap* map(int){return &m;}void release(){}
};
static void*current_thread(){return nullptr;}static void thread_terminate(void*){throw End{};}static void thread_block(void*){abort();}
static void (*worker)(void*,int);static int kernel_thread_start(decltype(worker) f,void*,thread_t*t){*t=(void*)1;worker=f;return 0;}static void thread_deallocate(thread_t){}
''')
    (tmp/'test.cc').write_text(r'''
#include "PongCpuPolicy.h"
int main(int argc,char**argv){
 assert(argc==5); policy=atoi(argv[2]);board=!strcmp(argv[1],"absent")?nullptr:argv[1];string path=argv[3];hwClamp=argv[4][0]=='1';invalid=argv[4][0]=='x';
 for(auto &r:regs){
   r[0]=1;r[0xb0/4]=1;
   for(unsigned i=0;i<4;++i){r[0x100/4+i]=(1u<<30)|(4u<<16)|(i<3?16*(i+1):48);r[0x320/4+i]=2;}
   if(hwClamp){r[0x30c/4]=4;r[0x20/4]=32;}
 }
 PongCpuPolicy::start();PongCpuPolicy::start();
 if(path=="off"){assert(!worker);return 0;}
 assert(worker);checkGovernor=path=="demand"&&!invalid;
 try{worker(nullptr,0);abort();}catch(End&){}
 unsigned down=0,up=0,mark=0;
 for(auto &line:logs){
  if(line.find("event=first-down")!=string::npos){++down;assert(line.find("row=0 request_readback=0")!=string::npos);}
  if(line.find("event=first-recovery")!=string::npos){++up;assert(line.find("row=1 request_readback=1")!=string::npos);}
  mark+=line.find("governor=load source=thor-default")!=string::npos;
 }
 bool def=board&&!strcmp(board,"thor")&&policy<0;
 assert(mark==def);assert(down==(def&&!invalid?3:0));assert(up==down);
 assert((fixedChecks==1)==(path=="fixed"));assert((ticks==33)==(path=="demand"));
 if(invalid)assert(regs[0][0x320/4]==2);
}
''')
    executable=tmp/'run'
    subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fsanitize=address,undefined','-O1','-I',str(tmp),'-I',str(driver),str(tmp/'test.cc'),'-o',str(executable)],check=True)
    n=0
    for board in ('thor','pong','absent'):
        for mode in (-1,0,1,2,3):
            path='off' if mode in (0,3) else 'demand' if mode==1 or (mode==-1 and board=='thor') else 'fixed'
            for value in ('0','1','x') if path=='demand' else ('0',):
                subprocess.run([str(executable),board,str(mode),path,value],check=True);n+=1
    print(f'{n} ARM64 ASan/UBSan policy scenarios passed with actual PongCpuPolicy.h')
