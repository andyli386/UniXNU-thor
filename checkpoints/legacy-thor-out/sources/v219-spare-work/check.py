from pathlib import Path
import json, subprocess, hashlib
p=Path(__file__).resolve().parent
s=(p/'candidate/submit/NativeAdrenoPublish.cpp').read_text()
h=s[s.index('static constexpr size_t kRenderSpareBytes'):s.index('#if PONG_GUEST_22H374\nextern "C" void thread_get_thread_name')]
t=s[s.index('static bool takeRenderSpare'):];t=t[:t.index('\n}\n')+3]
(p/'spare.inc').write_text(h+t)
startup=s[s.index('    unsigned prewarm=1;'):s.index('    gpuTraceEvent(GpuTraceConfig')]
assert 'if(!g.demand_spare)scheduleRenderSpare(2000)' in startup
assert 'g.demand_spare=prewarm==2;' in startup and 'if(!g.demand_spare || g.spare_reclaim)' in startup
assert 'thread_call_free(g.spare_reclaim)' in startup and 'IOSimpleLockFree(g.spare_lock)' in startup
demand=s[s.index('const bool eligible=g.prewarm_call'):s.index('if(timing.operation)timing.prep=',s.index('const bool eligible=g.prewarm_call'))]
assert 'request.bytes==kRenderSpareBytes' in demand and '!strcmp(connection->name_,"backboardd")' in demand
assert 'if(!g.demand_spare || prepared==kIOReturnSuccess)' in demand
src=(p/'candidate/submit/NativeAdrenoMemory.cpp').read_text()
b=src.index('IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out,bool')
end=src.index('void NativeAdrenoMemory::discardSystem',b)
pre=src[b:end]
assert pre.count('mayContinue && !mayContinue()')==2
assert pre.index('return kIOReturnAborted')<pre.index('descriptor->prepare()')<pre.index('for(size_t offset=0')<pre.index('status=kIOReturnAborted;break')<pre.index('NativeAdrenoMaintainPhysicalSpans')
assert pre.index('if(status) {\n        if(saved)IODeleteData')<pre.index('*out={descriptor,')
assert 'return prepareSystem(bytes,out,nullptr);' in src
for extra,label in (([], 'normal'),(['-DNO_TOUCH','-Wl,-undefined,dynamic_lookup'], 'missing')):
 a=subprocess.run(['clang++','-std=c++17','-O2','-g','-fsanitize=address,undefined',*extra,str(p/'check.cpp'),'-o',str(p/label)],text=True,capture_output=True)
 assert not a.returncode,a.stderr
 subprocess.run([str(p/label)],check=True)
print('PASS production selector and ABI, both cancellation intervals, partial span destruction and synchronous wire cleanup')
