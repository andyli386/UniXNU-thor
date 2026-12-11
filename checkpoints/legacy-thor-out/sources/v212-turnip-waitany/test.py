"""Exercise 2-sync WAIT_ANY and non-ANY controls from the real Darwin backend."""
import json
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parent
audit=root.parent/'v210-metal-ipc-audit'
old_driver=(root.parent/'v162-gpu-minimal/src/tu_knl_darwin.cc').read_text()
fixture=(audit/'probe100.cc').read_text().split('static void reset(){')[0]
tests=(root/'test.cpp.in').read_text()
# Only the simulated driver endpoints below are altered; production wait code is imported verbatim.
fixture=fixture.replace('static bool ready=false;', 'static unsigned selected=0,failedFence=0; static int retireResult=VK_SUCCESS; static bool ready=false;')
fixture=fixture.replace('assert(q.fence==target);','assert(q.fence==target || q.fence==target+1);')
fixture=fixture.replace('if(failure)return failure;', 'if(failure && q.fence==failedFence)return failure;')
fixture=fixture.replace('if(!ready){timedouts++;', 'if(!ready || (selected && q.fence!=selected)){timedouts++;')
fixture=fixture.replace('completions++;return VK_SUCCESS;', 'completions++;return retireResult;')

def function(source, signature):
    start=source.index(signature)
    return source[start:source.index('\n}',start)+2]

signature='static VkResult\nvk_darwin_sync_wait_many('
old_many=function(old_driver,signature)
cases=['poll-timeout','later-ready','signaled-after-unsent','device-lost','lost-second','finite-loss',
       'infinite-loss','drain-error','pending','all-later-ready','async-success']
report={}
for tag in ('control','candidate'):
    src=(root/tag/'tu_knl_darwin.cc').read_text()
    for name in ('dw_wait_fence_raw','dw_wait_fence_locked_free','darwin_sync_wait'):
        sig='static VkResult\n'+name+'('
        assert function(src,sig)==function(old_driver,sig)
    assert fixture.count(old_many)==1
    cc=root/f'test-{tag}.cc'
    cc.write_text(fixture.replace(old_many,function(src,signature))+tests)
    exe=root/f'test-{tag}'
    subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-O1','-fsanitize=address,undefined',
                    str(cc),'-o',str(exe)],check=True)
    rows={}
    for case in cases:
        try:
            p=subprocess.run([str(exe),case],timeout=1,capture_output=True,text=True,check=True)
            result,calls,reaps,remaining,ns=map(int,p.stdout.strip().split())
            rows[case]=dict(result=result,io_calls=calls,retire_calls=reaps,inflight=remaining,elapsed_ns=ns)
        except subprocess.TimeoutExpired:
            assert tag=='control' and case=='infinite-loss'
            rows[case]=dict(host_watchdog=True)
    report[tag]=rows

before=report['control']; after=report['candidate']
expected={'poll-timeout':(2,2,0,3),'later-ready':(0,2,1,1),'signaled-after-unsent':(0,0,0,3),
          'device-lost':(-4,1,0,3),'lost-second':(-4,2,0,3),'finite-loss':(-4,1,0,3),'infinite-loss':(-4,1,0,3),
          'drain-error':(-1,1,1,2),'pending':(0,0,0,3),'all-later-ready':(2,1,0,3)}
for k, values in expected.items():
    row=after[k]
    assert tuple(row[j] for j in ('result','io_calls','retire_calls','inflight'))==values,(k,row)
assert after['async-success']['result']==0 and after['async-success']['retire_calls']==1
assert before['poll-timeout']['io_calls']==4 and before['later-ready']['io_calls']==3
assert before['finite-loss']['result']==2 and before['infinite-loss']=={'host_watchdog':True}
(root/'test-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(f'{len(cases)} cases passed against the control, including an externally bounded infinite-wait reproduction.')
