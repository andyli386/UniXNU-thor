"""Compile both live governor sources; inject identical absolute clocks, idle counts, input, and MMIO."""
from pathlib import Path
import ast, difflib, os, subprocess, sys, tempfile
here=Path(__file__).resolve().parent
base=here.parent
old=base/'v212-integrated/device/drivers/ArmCpu'
v211=base/'v211-cpu-demand/prepare/test-policy.py'
module=ast.parse(v211.read_text())
literals=[k.value for k in ast.walk(module) if isinstance(k,ast.Constant) and isinstance(k.value,str)]
mock=next(k for k in literals if 'struct IOMemoryMap' in k)
mock=mock.replace('static vector<string> logs;', 'static vector<string> logs;static vector<uint64_t> votePrintTimes;')
mock=mock.replace('logs.emplace_back(line);', 'logs.emplace_back(line);if(strstr(line,"THOR CPU V213:")==line)votePrintTimes.push_back(stamp);')
old_driver_test=next(k for k in literals if 'checkGovernor=path=="demand"' in k)
clock=r'''
constexpr unsigned NSEC_PER_MSEC=1000000;
static void absolutetime_to_nanoseconds(uint64_t ticks,uint64_t *ns){*ns=ticks*10000/192;}
static void clock_interval_to_absolutetime_interval(unsigned n,unsigned scale,uint64_t *ticks){
 assert(scale==NSEC_PER_MSEC);*ticks=uint64_t(n)*19200;
}
'''
probes=r'''
static unsigned group,trig=8,load,age,cap,percore;
static bool input;
static uint64_t eventTime;
#ifndef NO_TOUCH_PROVIDER
extern "C" uint64_t pong_touch_last_event_time(void){return eventTime;}
#endif
static void IOSleep(unsigned ms){
 if(ms==3000)return;
 if(ms==500){++fixedChecks;throw End{};}
 assert(ms==32);
 if(ticks){printf("%u",ticks);for(auto &r:regs)printf(" %u",r[0x320/4]);puts("");}
 bool stress=getenv("THOR_TEST_REPEATED_INPUT")!=nullptr;
 if(++ticks>(stress?6000:22))throw End{};
 unsigned cpus[]={0,4,7};
 unsigned offset=ticks>=trig?(ticks-trig):10;
 if(stress && ticks>=trig)offset%=16;
 bool hot=offset<4;
 auto step=32*19200;
 for(unsigned c=0;c<8;c++)idle[c]+=(hot && c==cpus[group])?uint64_t(step)*(100-load)/100:step;
 stamp+=step;
 if(offset==0 && input)eventTime=age==999?stamp+1:stamp-uint64_t(age)*19200;
}
'''
main=r'''
#include "PongCpuPolicy.h"
int main(int argc,char **argv){
 assert(argc==9);
 group=atoi(argv[1]);load=atoi(argv[2]);age=atoi(argv[3]);input=age!=998;
 cap=atoi(argv[4]);policy=atoi(argv[5]);percore=atoi(argv[6]);invalid=atoi(argv[7]);board=argv[8];
 unsigned mults[]={0,36,56,62,71,81,94,110,130,156,157,157};
 for(auto &r:regs){
    r[0]=1;r[0xb0/4]=percore;
    for(unsigned i=0;i<sizeof(mults)/sizeof(*mults);++i)
       r[0x100/4+i]=(mults[i]?1u<<30:0)|(i==3||i>=10?1u:4u)<<16|mults[i];
    if(cap){r[0x30c/4]=4;r[0x20/4]=cap;}
 }
 PongCpuPolicy::start();
 if(!worker)return 0;
 try{worker(nullptr,0);abort();}catch(End&){}
 size_t index=0;
 for(const auto &line:logs)if(line.rfind("THOR CPU V213:",0)==0){
   auto printUs=votePrintTimes.at(index++)*10/192;
   fprintf(stderr,"%.*s print_us=%llu\n",int(line.size()-1),line.c_str(),(unsigned long long)printUs);
 }
 for(unsigned i=0;i<3;++i){
   auto &d=PongCpuPolicy::domains[i];
   if(d.live)for(unsigned c=0;c<(percore?d.count:1);++c)assert(regs[i][0x320/4+c]==*d.pdmem);
 }
}
'''
subprocess.run(['xcrun','--find','clang++'],check=True,stdout=subprocess.DEVNULL)
with tempfile.TemporaryDirectory() as d:
    tmp=Path(d)
    for h in ['IOKit/IOLib.h','IOKit/IODeviceMemory.h','kern/thread.h','kern/clock.h','pexpert/pexpert.h']:
        p=tmp/h;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('#include "mock.h"\n')
    def compile(name,src,driver,defs=()):
        (tmp/'test.cc').write_text(src)
        cmd=['xcrun','clang++','-arch','arm64','-std=c++17','-O1','-fsanitize=address,undefined','-Wno-ignored-attributes',
             *defs,'-I',str(tmp),'-I',str(driver),str(tmp/'test.cc'),'-o',str(tmp/name)]
        subprocess.run(cmd,check=True)
    legacy=mock.replace('static void IOSleep(unsigned ms){',clock+'\nstatic void IOSleep(unsigned ms){')
    (tmp/'mock.h').write_text(legacy)
    compile('legacy',old_driver_test,here,['-Wl,-U,_pong_touch_last_event_time'])
    totals=0
    for board in ('thor','pong','absent'):
        for mode in (-1,0,1,2,3):
            path='off' if mode in (0,3) else 'demand' if mode==1 or (mode==-1 and board=='thor') else 'fixed'
            for value in ('0','1','x') if path=='demand' else ('0',):
                subprocess.run([str(tmp/'legacy'),board,str(mode),path,value],check=True);totals+=1
    print(f'v211 regression matrix: {totals} passed',flush=True)
    (tmp/'mock.h').write_text(mock[:mock.index('static void IOSleep(')]+clock+probes+mock[mock.index('struct IOMemoryMap'):])
    compile('A',main,old)
    compile('B',main,here)
    compile('B-missing',main,here,['-DNO_TOUCH_PROVIDER','-Wl,-U,_pong_touch_last_event_time'])
    def run(exe,group,load,age,cap,mode,percore,invalid,board):
        cmd=[str(tmp/exe),*map(str,[group,load,age,cap,mode,percore,invalid,board])]
        r=subprocess.run(cmd,capture_output=True,check=True,text=True);out=r.stdout
        vs=r.stderr.splitlines()
        if vs:
            assert exe=='B' and board=='thor' and mode==-1 and not invalid
            assert all('THOR CPU V213:' in v and 'busy=' in v and 'cap_khz=' in v and 'lmh=' in v for v in vs)
            for v in vs:
                fields={k:int(n,0) for k,n in (f.split('=') for f in v.split() if '=' in f)}
                assert fields['print_us']-fields['touch_us']>=64000 and fields['print_us']>=fields['vote_us']
                assert fields['cpu']==(0,4,7)[group] and fields['busy']>=90 and fields['age_us']<64000
                assert fields['request_khz']>fields['normal_khz']>=2*fields['prior_khz']
                assert fields['request_khz']<=fields['cap_khz'] and fields['request_row']==fields['readback']
                assert fields['cap_khz']==(min(cap*19200,(1804800,2496000,2995200)[group]) if cap else (1804800,2496000,2995200)[group])
                assert fields['lmh']==(4 if cap else 0)
        elif exe=='B' and load>=90 and age in (0,1,63) and not cap and not invalid and board=='thor' and mode==-1:
            raise AssertionError('missing real touch vote receipt')
        return [list(map(int,row.split()))[1:] for row in out.splitlines()]
    cases=0
    def pair(*args):
        global cases
        cases+=1
        return run('A',*args),run('B',*args)
    maxrow=[6,8,9]
    for group in range(3):
        for percore in (0,1):
            args=(group,100,1,0,-1,percore,0,'thor')
            a,b=pair(*args)
            # LUT includes a non-normal (1-core) interior entry at index 3 and an above-cap boost entry at 10.
            assert a[7][group]==1 and b[7][group]==maxrow[group],(group,a,b)
            assert all(r[c]==0 for r in b for c in range(3) if c!=group)
            assert all(r[group] not in (3,10) for r in a+b)
            # Four consecutive idle intervals after the burst are required before dropping.
            assert [r[group] for r in b[11:15]]==[maxrow[group]]*3+[0]
            assert run('B-missing',*args)==a
            for age in (0,63,64,65,998,999):
                a,b=pair(group,100,age,0,-1,percore,0,'thor')
                assert b[7][group]==(maxrow[group] if age<64 else a[7][group])
                if age in (64,65,998):assert a==b
            for load in (0,50,88,89,90,91):
                a,b=pair(group,load,1,0,-1,percore,0,'thor')
                if load<90:assert a==b
                else:assert b[7][group]==maxrow[group]
            for cap,row in ((16,0),(36,1),(63,2),(70,2)):
                a,b=pair(group,100,1,cap,-1,percore,0,'thor')
                assert max(r[group] for r in b)==row
            for board,mode,invalid in [('pong',1,0),('thor',1,0),('thor',-1,1),('thor',2,0),('thor',0,0)]:
                a,b=pair(group,100,1,0,mode,percore,invalid,board)
                assert a==b
        print('synthetic domain',group, 'rows at 32/64/96/128 ms:',
              'v212', [r[group] for r in run('A',group,100,1,0,-1,0,0,'thor')[7:11]],
              'candidate', [r[group] for r in run('B',group,100,1,0,-1,0,0,'thor')[7:11]],flush=True)
    print(f'{cases} paired ASan/UBSan ARM64 traces passed; plus 6 absent-provider comparisons')
    stress=subprocess.run([str(tmp/'B'),'0','100','1','0','-1','1','0','thor'],
                          env=dict(os.environ,THOR_TEST_REPEATED_INPUT='1'),capture_output=True,text=True,check=True)
    vals=[{k:int(v,0) for k,v in (f.split('=') for f in line.split() if '=' in f)} for line in stress.stderr.splitlines()]
    assert len(vals)==8
    assert all(b['vote_us']-a['vote_us']>=15_000_000 for a,b in zip(vals,vals[1:]))
    assert all(r['print_us']-r['touch_us']>=64000 for r in vals)
    print('192 s of repeated touch/busy bursts: 8 receipts, spacing >=15 s, all printed after the touch window')
