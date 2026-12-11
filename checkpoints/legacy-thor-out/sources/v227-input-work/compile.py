from pathlib import Path
import hashlib,json,subprocess,shutil
w=Path(__file__).resolve().parent;r=w.parent/'v226-unified'
orig=r/'build-tree/build/armcpu'
d='device/drivers/ArmCpu'
shutil.copy2(r/d/'ArmCpu.cpp',w/d/'ArmCpu.cpp')
cmd=json.loads((orig/'build-report.json').read_bytes())['command']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for tag,src in [('parent',r),('candidate',w)]:
    argv=list(cmd)
    out=w/f'ArmCpu-{tag}.o'
    argv[argv.index('-c')+1]=str(src/d/'ArmCpu.cpp')
    argv[argv.index('-o')+1]=str(out)
    with (w/f'compile-{tag}.log').open('w') as l:subprocess.run(argv,stdout=l,stderr=subprocess.STDOUT,check=True)
    assert 'arm64' in subprocess.check_output(['file',out],text=True)
    if tag=='parent':assert sha(out)==sha(orig/'ArmCpu.o')
    else:assert sha(out)!=sha(orig/'ArmCpu.o')
    print(tag,sha(out))
