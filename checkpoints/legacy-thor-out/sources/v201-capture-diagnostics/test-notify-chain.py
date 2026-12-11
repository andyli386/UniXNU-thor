"""Run the shipped trigger and both consumers on macOS, redirecting journals to a fixture."""
import json,os,pathlib,re,shutil,subprocess,tempfile,time
from pathlib import Path
base=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    d=Path(td); logs=d/'logs'; logs.mkdir()
    # The kernel's notification service, continuous clock, task sampling, file
    # writes, and checksums are the production implementations. Only paths change.
    for file in ('swipe_watch.h','swipe_runtime.h','stall_store.h','swipe_stack.h'):
        s=(base/file).read_text()
        for prefix in ('/private/var/mobile/Library/Logs','/private/var/logs'):
            s=s.replace('"'+prefix+'"','"'+str(logs)+'"')
        (d/file).write_text(s)
    (d/'main.c').write_text(r'''
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
static uint64_t monotonic_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#include "swipe_runtime.h"
int main(int argc,char **argv) {
    const char *role=getprogname();
    if (!strcmp(role,"SpringBoard") || !strcmp(role,"backboardd")){swipe_consume((void *)role);return 1;}
    if(argc!=3)return 2;
    struct swipe_channel c;if(!swipe_channel_init(&c,"runningboardd"))return 3;
    struct swipe_monitor m={.event=strtoull(argv[1],NULL,10),.contact=26,.swap=7378,.sample_at=monotonic_ms()*1000};
    if(!m.event)m.event=monotonic_ms()*1000;
    unsigned reason=atoi(argv[2]);swipe_publish(reason,&m,monotonic_ms()*1000,&c);
    printf("%s %llu\n",c.boot,(unsigned long long)m.event);
}
''')
    subprocess.run(['xcrun','clang','-O1',str(d/'main.c'),'-o',str(d/'producer')],check=True)
    for role in ('SpringBoard','backboardd'): (d/role).symlink_to('producer')
    children=[subprocess.Popen([str(d/r)]) for r in ('SpringBoard','backboardd')]
    try:
        def await_count(pattern,n):
            limit=time.monotonic()+8
            while time.monotonic()<limit:
                paths=list(logs.glob(pattern))
                if len(paths)>=n and all(b'END ' in p.read_bytes() for p in paths):return paths
                time.sleep(.05)
            raise AssertionError((pattern,[(p.name,p.stat().st_size) for p in logs.iterdir()]))
        time.sleep(.35)
        boot,event=subprocess.check_output([str(d/'producer'),'0','1'],text=True).split()
        initial=await_count('ThorSwipeStack-*-0.txt',2)
        subprocess.run([str(d/'producer'),event,'2'],check=True,stdout=subprocess.DEVNULL)
        after=await_count('ThorSwipeStack-*-2.txt',2)
        for f in [*initial,*after]:
            data=f.read_text(); assert f'boot={boot}' in data and f'event={event}' in data
            assert 'THREAD' in data and data.startswith('BEGIN') and 'END ' in data
        assert len(list(logs.glob('ThorStall-*.bin')))==3
        print('Darwin notify: 1 real publisher, 2 independently scheduled consumers, 3 checksummed journals, 4 completed same-event thread stacks')
        print('boot='+boot+' event='+event+' roles=SpringBoard,backboardd reasons=1,2')
    finally:
        for proc in children:proc.terminate()
        for proc in children:proc.wait()
