from pathlib import Path
import subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from recovery_transport import boot_recovery
before='target fastboot interface unavailable'
def run(sequence,expected_delays,success):
    sent=[];delays=[]
    def checked(cmd,timeout):
        assert cmd==['verified-recovery','--boot'] and timeout==120
        step=sequence[len(sent)];sent.append(step)
        if step=='OKAY':return step
        if isinstance(step,Exception):raise step
        raise subprocess.CalledProcessError(1,cmd,output=step)
    try: assert boot_recovery('verified-recovery',checked,delays.append)=='OKAY' and success
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):assert not success
    assert delays==expected_delays and len(sent)==len(sequence)
run(['OKAY'],[],True)
run([before,'OKAY'],[1],True)
run([before,before,before,before],[1,3,8],False)
run(['Sent 36 MiB\n'+before],[],False)
run(['boot acknowledgement timed out'],[],False)
run([subprocess.TimeoutExpired('sender',120)],[],False)
print('6 pre-transfer retry and ambiguous-outcome cases passed')
