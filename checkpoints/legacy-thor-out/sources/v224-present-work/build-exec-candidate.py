from pathlib import Path
from difflib import unified_diff
rel = 'build-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
base = (Path('../v223-unified') / rel).read_text()
lo = base.index('static int\nthor_backboard_display_exec(')
hi = base.index('\n#endif',lo)
func = base[lo:hi]
a = func.index('\t\t\t/* QuartzCore reads its server-side')
b = func.index('\n\t\t}',a)
assert func.count('THOR LAYERHOST V217: hardware backboardd') == 1
new = func[:a] + '''\t\t\t/* Let QuartzCore select the hardware LayerHost policy at launch. */
			printf("THOR LAYERHOST V224: hardware backboardd async_policy=%s\\n",
			    existing_async_policy ? "provided" : "framework-default");''' + func[b:]
assert 'if (!existing_async_policy' not in new
candidate = base[:lo]+new+base[hi:]
Path('v224-native-layerhost.patch').write_text(''.join(unified_diff(base.splitlines(True),candidate.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel)))
harness=Path('../v217-render-work/test-exec.c').read_text()
for stage, function in [('baseline',func),('candidate',new)]:
    directory=Path('exec-tests')/stage
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'test-exec-function.inc').write_text(function+'\n')
    tests=harness
    if stage=='candidate':
        tests=tests[:tests.index('static void two(')]+tests[tests.index('int main(void)'):]
        tests=tests.replace('two(ptr);','check(metal,0,ptr,1);').replace('fail_call=2;check(metal,7,ptr,1);','fail_call=2;check(metal,0,ptr,1);assert(calls==1);')
        anchor='setup(false,true,1,NULL);check(NULL,0,ptr,1);'
        tests=tests.replace(anchor, anchor+'''
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=0");check(metal,0,ptr,1);assert(!strcmp(data,"CA_DISABLE_ASYNCHRONOUS=0"));check(NULL,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=1");check(metal,0,ptr,1);assert(!strcmp(data,"CA_DISABLE_ASYNCHRONOUS=1"));
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal);check(metal,0,ptr,1);assert(calls==1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)-1;check(NULL,0,ptr,0);
''')
    (directory/'test-exec.c').write_text(tests)
