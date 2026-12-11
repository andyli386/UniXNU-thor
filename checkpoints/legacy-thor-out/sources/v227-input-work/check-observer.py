"""Exercise the actual EPSS workers with and without the read-only receipt."""
import json,re,shutil,subprocess
from pathlib import Path
w=Path(__file__).resolve().parent
p=w/"cpu-tests"; p.mkdir(exist_ok=True)
old=w.parent/"v224-settings-work/cpu-tests"
for x in ["IOKit","kern","pexpert"]:
    shutil.copytree(old/x,p/x,dirs_exist_ok=True)
s=(old/"mock.h").read_text().replace('if(sc("thermal"))return c==7;', 'if(sc("thermal")||sc("equal")||sc("above")||sc("zero")||sc("unknown-irq"))return c==7;')
s=s.replace('if(sc("thermal") && at>=288', '''if(sc("equal")||sc("above")||sc("zero")||sc("unknown-irq")) {
        unsigned xo[]={0,36,48,56,62,71,81,94,100,110,120,130,145,156,157,157};
        regs[2][0x30c/4]=sc("unknown-irq")?1:4;
        regs[2][0x20/4]=sc("zero")?0:sc("above")?200:xo[regs[2][0x320/4]];
    }
    if(sc("thermal") && at>=288''')
(p/"mock.h").write_text(s)
s=(old/"test.cc").read_text().replace('if(s.rfind("THOR CPU V224: touch_us=",0)==0)', 'if(s.rfind("THOR CPU V224: touch_us=",0)==0 || s.rfind("THOR CPU LIMIT V227:",0)==0)')
(p/"test.cc").write_text(s)
for exe,src in [("old",w.parent/"v226-unified"),("new",w)]:
 subprocess.run(["xcrun","clang++","-std=c++17","-O1","-arch","arm64","-fsanitize=address,undefined","-I",str(p),"-I",str(src/"device/drivers/ArmCpu"),str(p/"test.cc"),"-o",str(p/exe)],check=True)
def run(tag,*args):
 x=subprocess.run([p/tag,*args],text=True,capture_output=True,check=True)
 return x.stdout.splitlines(),x.stderr.splitlines()
cases=['early','late','thermal','idle','no-touch','future','percore','capped','repeated','migrate','equal','above','zero','unknown-irq','invalid']
res={}
for board,policy in [('thor','-1'),('thor','1'),('thor','2'),('thor','0'),('pong','-1')]:
 for case in cases:
    args=(case,board,policy)
    a,log=run('old',*args);b,lines=run('new',*args)
    marker='THOR CPU LIMIT V227:'
    notes=[l for l in lines if l.startswith(marker)]
    assert a==b and [l for l in lines if not l.startswith(marker)]==log,args
    if notes:
        assert board=='thor' and policy=='-1' and len(notes)<=13,args
        values=dict(re.findall(r'(\w+)=([0-9/]+)',notes[0])); n=int(values['n'])
        for i,(active,equal,below) in enumerate(zip(*[[int(x) for x in values[field].split("/")] for field in ['pending','equal','below']])):
            assert 0<=equal+below<=active<=n
            if case=='equal' and i==2: assert equal==active and active>0
            if case=='zero' and i==2: assert active>0 and equal==below==0
            if case=='above' and i==2: assert active>0 and equal==below==0
        res[case]=values
    elif board=='thor' and policy=='-1' and case in ['equal','thermal','capped','above','zero']: raise AssertionError(args)
print('75 actual baseline/candidate scenario pairs including sustained/pulsed, invalid, zero, unrelated interrupts, both boards and explicit modes. All original register and timer traces identical. ASan + UBSan pass.')
print(json.dumps(res,indent=2))
