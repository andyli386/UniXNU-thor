"""Replay the exact frozen boot's input/heartbeat bytes through both generations.
The Mach source starts at kernel-time 1332 s and advances in real time. The
user CLOCK_MONOTONIC reading trails by the captured 20.465 s. Only the fixture's
clock anchors, log directories and Darwin notify namespace are redirected.
"""
import json, pathlib, subprocess, tempfile, time, re, os, uuid
from pathlib import Path
base=Path(__file__).resolve().parent
src=base.parent/'recovery-v201-freeze-20261120T051707Z.8KYz8c/Data/logs/PongConsole-v172.txt'
lines=src.read_bytes().splitlines(keepends=True)
pattern=re.compile(rb'^\[\s*(\d+)\.(\d+)\]:')
status=next(i for i,l in enumerate(lines) if b'uptime_ms=1306850 cursor=424246' in l)
m=pattern.match(lines[status-1]); assert m
offset=int(m[1])*1000000+int(m[2])-1306850000
assert offset==20464686
fixture=[l for l in lines if (m:=pattern.match(l)) and 1332<=int(m[1])<=1337]
assert sum(b'Pong Touch: edge' in l for l in fixture)==22

HOST=r'''
#include <sys/sysctl.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdio.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <dispatch/dispatch.h>
static uint64_t real_raw_us(void){
    mach_timebase_info_data_t tb;mach_timebase_info(&tb);
    return (uint64_t)((__uint128_t)mach_absolute_time()*tb.numer/(1000ull*tb.denom));
}
static uint64_t source_us(void){
    uint64_t anchor=strtoull(getenv("THOR_ORIGIN"),NULL,10);
    uint64_t now=real_raw_us();
    return now>=anchor ? 1332000000+(now-anchor) : 1332000000-(anchor-now);
}
static uint64_t monotonic_ms(void){
    return (source_us()-strtoull(getenv("THOR_OFFSET"),NULL,10))/1000;
}
static uint64_t fixture_ticks(void){
    mach_timebase_info_data_t tb;mach_timebase_info(&tb);
    return (uint64_t)((__uint128_t)source_us()*1000ull*tb.denom/tb.numer);
}
#define mach_absolute_time fixture_ticks
#include "swipe_runtime.h"
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"anchor")){printf("%llu\n",(unsigned long long)real_raw_us());return 0;}
    const char *role=getprogname();
    if(!strcmp(role,"SpringBoard")||!strcmp(role,"backboardd")){
      pthread_t thread; if(pthread_create(&thread,NULL,swipe_consume,(void *)role)!=0)return 4;
      if(getenv("THOR_DELAY_MAIN")) {for(;;)sleep(60);}
      dispatch_main();
    }
    if(argc!=2)return 3;
    FILE *f=fopen(argv[1],"rb");if(!f)return 5;
    struct swipe_channel c;if(!swipe_channel_init(&c,"runningboardd"))return 6;
    struct swipe_stream s={0};char line[4096];uint64_t dispatched=0;
    while(fgets(line,sizeof(line),f)){
      unsigned sec,us;if(sscanf(line,"[ %u.%u]",&sec,&us)!=2)continue;
      uint64_t at=(uint64_t)sec*1000000+us;
      while(source_us()<at)usleep(1000);
      size_t n=strlen(line),off=0;
      while(off<n){size_t k=n-off>13?13:n-off;swipe_bytes(&s,line+off,k,swipe_publish,&c);off+=k;}
#if RUN_OLD
      swipe_tick(&s.watch,monotonic_ms()*1000,swipe_publish,&c);
#else
      swipe_tick(&s.watch,capture_event_us(),swipe_publish,&c);
#endif
      if(s.watch.notified && !dispatched)dispatched=s.watch.notified;
    }
    printf("source first qualifying event=%llu source-now=%llu libc-now=%llu\n", (unsigned long long)dispatched,(unsigned long long)source_us(),(unsigned long long)(monotonic_ms()*1000));
    return !dispatched;
}
'''
def read_events(root):
 import importlib.util
 sp=importlib.util.spec_from_file_location('journal',base/'read-stall-events.py')
 mod=importlib.util.module_from_spec(sp);sp.loader.exec_module(mod)
 return {p.stem.split('-')[-1]:[row['line'] for row in mod.read_events(p,p.stem.split('-')[-1])[1]] for p in root.glob('*.bin')}
def trial(d,source,old,mode):
 out=d/'logs';out.mkdir()
 for p in source.glob('*.h'):
  txt=p.read_text().replace('"/private/var/logs"','"'+str(out)+'"').replace('"/private/var/mobile/Library/Logs"','"'+str(out)+'"')
  txt=re.sub(r'com\.pong\.thor\.swipe-v20[12]\.',f'com.pong.thor.swipetest.{d.name}{uuid.uuid4().hex}.',txt)
  (d/p.name).write_text(txt)
 (d/'h.c').write_text(HOST)
 (d/'source.txt').write_bytes(b''.join(fixture))
 exe=d/'runningboardd'
 subprocess.run(['xcrun','clang','-O1','-std=gnu11',f'-DRUN_OLD={int(old)}',str(d/'h.c'),'-o',str(exe)],check=True)
 for role in ('SpringBoard','backboardd'):(d/role).symlink_to(exe)
 origin=int(subprocess.check_output([str(exe),'anchor'],text=True))+600000
 env=dict(os.environ,THOR_OFFSET=str(offset),THOR_ORIGIN=str(origin))
 if mode=='independent':env['THOR_DELAY_MAIN']='1'
 children=[subprocess.Popen([str(d/role)],env=env) for role in ('SpringBoard','backboardd')]
 try:
  if mode=='independent':
   time.sleep(9.4)
   events=read_events(out)
   for role in ('SpringBoard','backboardd'):
    for reason in (4,5):
     assert any('stage=stack-complete' in x and f'reason={reason}' in x for x in events[role]),events
     stacks=[p for p in out.glob(f'ThorSwipeStack-{role}-*.txt') if f'reason={reason}\n' in p.read_text()]
     assert len(stacks)==1 and 'END role=' in stacks[0].read_text()
   print('independent: both UI roles persisted main-queue delayed + periodic stacks; no console, gestures or notify producer',flush=True)
   return
  stdout=subprocess.check_output([str(exe),str(d/'source.txt')],env=env,text=True)
  time.sleep(.5)
  events=read_events(out)
  print(('old' if old else 'new')+': '+stdout.strip(),flush=True)
  if old:
   assert 'first qualifying event=1334269251' in stdout,stdout
   assert not list(out.glob('ThorSwipeStack-*')),events
   assert all(len(log)==1 and 'stage=startup' in log[0] for log in events.values()),events
   print('old: recognized reverse gesture, producer rejected it before writing/notifying; no swipe stacks',flush=True)
  else:
   assert 'first qualifying event=1334063277' in stdout,stdout
   for role in ('SpringBoard','backboardd'):
    assert any('event_us=1334063277 reason=1' in x and 'stage=stack-complete' in x for x in events[role]),events
    stacks=list(out.glob(f'ThorSwipeStack-{role}-0.txt'))
    assert len(stacks)==1 and 'END role=' in stacks[0].read_text()
   print('new: first recognized horizontal contact 3, one publisher and two real UI-role processes produced matching complete stacks on APFS despite 20.465s offset',flush=True)
 finally:
  for p in children:p.terminate()
  for p in children:p.wait()
with tempfile.TemporaryDirectory() as td:
 import concurrent.futures
 root=Path(td); tasks=[]
 with concurrent.futures.ThreadPoolExecutor(3) as pool:
  for name,source,old,mode in [('old',base.parent/'v201-capture-diagnostics',True,'replay'),('new',base,False,'replay'),('independent',base,False,'independent')]:
   d=root/name;d.mkdir();tasks.append(pool.submit(trial,d,source,old,mode))
  for task in tasks:task.result()
