"""Replay a time-based load on the legacy and revised real EPSS governor workers."""
from pathlib import Path
import ast,subprocess,re,json
w=Path(__file__).resolve().parent;out=w.parent
p=w/'cpu-tests';p.mkdir(exist_ok=True)
def strings(rel):
    tree=ast.parse((out/rel).read_text());return [k.value for k in ast.walk(tree) if isinstance(k,ast.Constant) and isinstance(k.value,str)]
mock=next(s for s in strings('v211-cpu-demand/prepare/test-policy.py') if 'struct IOMemoryMap' in s)
clock=next(s for s in strings('v213-cpu-work/test-cpu.py') if 'constexpr unsigned NSEC_PER_MSEC' in s and 'apptime' not in s)
probe=r'''
#include <algorithm>
#include <map>
static unsigned at, interval, edge=256;
static unsigned rowAtTick[3], was[3];
static const char *scenario;
static std::vector<std::array<unsigned,6>> samples;
static unsigned cycle=0;
static bool sc(const char *n){return !strcmp(scenario,n);}
#ifndef OMIT_PROVIDER
extern "C" uint64_t pong_touch_last_event_time(void){
    if(sc("no-touch"))return 0;
    if(sc("future"))return stamp+1;
    if(sc("repeated") && at>=256)return (256+(at-256)/640*640)*19200ull;
    return at>=edge?uint64_t(edge)*19200:0;
}
#endif
static bool loadCPU(unsigned t,unsigned c){
    if(sc("thermal"))return c==7;
    if(sc("idle"))return false;
    if(sc("uniform"))return true;
    unsigned origin=sc("repeated") && t>=256?(256+(t-256)/640*640):256;
    if(sc("late") || sc("capped") || sc("percore") || sc("repeated") || sc("migrate"))
        return (c==4 || (c==5 && sc("migrate"))) && t>=origin+96 && t<origin+224 &&
               (!sc("migrate") || c==4+(t/16)%2);
    return c==4 && t>=origin && t<origin+400;
}
static void IOSleep(unsigned ms){
    if(ms==3000)return;
    if(ms==500){fixedChecks++;throw End{};}
    assert(ms==8||ms==32);
    if(at) samples.push_back({at,interval,regs[0][0x320/4],regs[1][0x320/4],regs[2][0x320/4],regs[2][0x30c/4]});
    if(at>=(sc("repeated")?640*60:960))throw End{};
    for(unsigned t=at;t<at+ms;t++) {
        for(unsigned c=0;c<8;c++)if(!loadCPU(t,c))idle[c]+=19200;
    }
    at+=ms;stamp+=ms*19200u;interval=ms;
    if(sc("thermal") && at>=288 && at<416){regs[2][0x30c/4]=4;regs[2][0x20/4]=100;}
    else if(sc("thermal")){regs[2][0x30c/4]=0;regs[2][0x20/4]=0;}
}
'''
main=r'''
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
 for(const auto&s:logs)if(s.rfind("THOR CPU V224: touch_us=",0)==0)fprintf(stderr,"%s",s.c_str());
 if(sc("percore")){
   unsigned first[]={0,4,7},end[]={4,7,8};
   for(unsigned i=0;i<3;i++)for(unsigned c=first[i];c<end[i];c++)
       assert(regs[i][0x320/4+c-first[i]]==pdmem[0x804/4+i]);
 }
 return 0;
}
'''
mock=mock[:mock.index('static void IOSleep')]+clock+probe+mock[mock.index('struct IOMemoryMap'):]
(p/'mock.h').write_text('#include <array>\n'+mock)
for h in ['IOKit/IOLib.h','IOKit/IODeviceMemory.h','kern/thread.h','kern/clock.h','pexpert/pexpert.h']:
    dest=p/h;dest.parent.mkdir(exist_ok=True,parents=True);dest.write_text('#include "mock.h"\n')
(p/'test.cc').write_text(main)
for exe,src in [('base',out/'v223-unified'),('new',w),('no-provider',w)]:
    defs=['-DOMIT_PROVIDER','-Wl,-U,_pong_touch_last_event_time'] if exe=='no-provider' else []
    subprocess.run(['xcrun','clang++','-std=c++17','-O1','-arch','arm64','-fsanitize=address,undefined','-Wno-unused-variable',*defs,'-I',str(p),'-I',str(src/'device/drivers/ArmCpu'),str(p/'test.cc'),'-o',str(p/('policy-'+exe))],check=True)
def run(exe,scenario,board='thor',mode=-1):
    p1=subprocess.run([p/('policy-'+exe),scenario,board,str(mode)],capture_output=True,text=True,check=True)
    return [[int(n) for n in row.split()] for row in p1.stdout.splitlines()],p1.stderr.splitlines()
for board in ('pong','thor'):
    for mode in [0,1,2,99]:
        for case in ['early','idle','thermal','invalid']:
            assert run('base',case,board,mode)==run('new',case,board,mode)
for case in ['idle','invalid','no-touch','future']:
    a,_=run('base',case);b,l=run('new',case)
    assert a==b and all(x[1]==32 for x in b) and (not l or (case in ('idle','invalid') and len(l)==1))
a,_=run('base','no-touch');b,l=run('no-provider','no-touch')
assert a==b and not l
stats={}
for case in ['early','late','percore','capped','migrate']:
    old,_=run('base',case);new,notes=run('new',case)
    assert len(notes)==1 and 'touch_us=256000 ' in notes[0],(case,notes)
    assert 'first_us=' in notes[0] and 'min_cap_khz=' in notes[0]
    assert all(x[2]==0 and x[4]==0 for x in new)
    assert all((x[1]==32 or 256<x[0]<=528) for x in new)
    if case=="migrate" and not any(x[1]==8 for x in new):
        assert new==old and max(x[3] for x in new)==0
    else:
        assert any(x[1]==8 for x in new)
    peak=max(a[3] for a in old)
    ot=next(x[0] for x in old if x[3]>=peak)
    nt=next(x[0] for x in new if x[3]>=peak)
    stats[case]=dict(old=ot,new=nt,ms_saved_in_model=ot-nt,receipt=notes[0])
    if case in ('late','percore','capped'):assert nt<ot
    if case=='capped':assert max(x[3] for x in new)<=8
a,_=run('base','thermal');b,_=run('new','thermal')
assert any(x[5]==4 and x[4]>8 for x in a)
assert all(x[4]<=8 for x in b if x[5]==4)
assert max(x[4] for x in b if x[0]>512)>8
a,_=run('base','repeated');b,log=run('new','repeated')
assert len(log)==48 and len({re.search('touch_us=(\\d+)',s)[1] for s in log})==48
assert all(x[3]==0 for x in b if x[0]>=256 and (x[0]-256)%640>=440)
(w/'cpu-test-results.json').write_text(json.dumps(stats,indent=2)+'\n')
print('PASS 32 forced-board/mode cases, idle/stale/missing clock, real workers / thermal ceiling, per-core registers, mixed sibling load, bounded 60-burst rearming')
print(json.dumps(stats,indent=2))
