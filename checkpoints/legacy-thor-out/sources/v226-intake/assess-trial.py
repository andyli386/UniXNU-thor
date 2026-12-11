"""Join Settings navigation, framebuffer, WLAN and modem evidence for one Thor boot."""
import argparse
import json
import re
import runpy
from pathlib import Path
from uuid import UUID

out = Path(__file__).resolve().parent.parent
radios = runpy.run_path(str(out/'v226-radio-work/assess-radios.py'))
general = runpy.run_path(str(out/'v224-settings-work/report-general.py'))
role = re.compile(r'THOR APP ROLE V205: at_us=(\d+) pid=(\d+) foreground=([01]) name=Preferences$')
frame_rate = re.compile(r'MiniIOMobileFramebuffer: (\d+) frames in (\d+) ms .*?, (\d+) us each in the driver, after (\d+) us waiting for the GPU.*?; (\d+) swaps came a refresh late themselves')
panel_rate = re.compile(r'THOR DSI 120: hardware frames=(\d+) elapsed_us=(\d+) refresh_tenths=(\d+)')
free = re.compile(r'PONG GPU MEM: free backboardd pid=(\d+) bytes=(\d+) spans=\d+ elapsed_us=(\d+) lock_wait_us=(\d+) lock_hold_us=(\d+) prep_us=0 status=0x0$')
detail = re.compile(r'PONG GPU MEM FREE DETAIL: pid=(\d+) bytes=(\d+) drain_us=(\d+) passes=\d+ unwire_us=(\d+).*? vm_us=(\d+)')
def graphics(lines):
    active={}
    intervals=[]
    windows=[]
    rates=[]
    frees=[]
    reclaim=[]
    scanout_backings=[]
    layerhost_policies=[]
    cpu_windows=[]
    previous=None
    for at,line in lines:
        if 'THOR SURFACE RECLAIM V224:' in line:
            reclaim.append(dict(at_us=at,fields={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line.split('THOR SURFACE RECLAIM V224:',1)[1])}))
        if 'THOR SCANOUT BACKING V224:' in line:
            scanout_backings.append(dict(at_us=at,fields=dict(re.findall(r'(\w+)=(\S+)',line.split('THOR SCANOUT BACKING V224:',1)[1]))))
        if 'THOR LAYERHOST V224: hardware backboardd async_policy=' in line:
            layerhost_policies.append(dict(at_us=at,policy=line.rsplit('=',1)[1].strip()))
        if 'THOR CPU V224:' in line:
            cpu_windows.append(dict(at_us=at,record=line.split('THOR CPU V224:',1)[1].strip()))
        if m:=role.search(line):
            stamp,pid,state=map(int,m.groups())
            if state:
                active.setdefault(pid,stamp)
            elif pid in active:
                intervals.append((active.pop(pid),stamp,pid))
        if m:=frame_rate.search(line):
            frames,ms,driver,gpu,late=map(int,m.groups())
            if ms:
                windows.append(dict(start_us=at-ms*1000,end_us=at,writes=frames,
                    milliseconds=ms,writes_per_second=round(frames*1000/ms,2),
                    driver_mean_us=driver,gpu_wait_mean_us=gpu,late_submissions=late))
        if m:=panel_rate.search(line):
            frames,us,hz10=map(int,m.groups())
            if us:rates.append(dict(at_us=at,frames=frames,elapsed_us=us,reported_hz=hz10/10))
        if previous is not None and (m:=detail.search(line)) and 0<=at-previous[0]<=1000:
            pid,n,drain,unwire,vm=map(int,m.groups())
            _,ppid,expected,elapsed,wait,held=previous
            if (pid,n)==(ppid,expected):
                frees.append(dict(at_us=at,bytes=n,elapsed_us=elapsed,gate_wait_us=wait,
                                  gate_held_us=held,drain_us=drain,vm_us=vm,unwire_us=unwire))
        previous=None
        if (m:=free.search(line)) and int(m[2]) in (18432000,18841600):
            previous=(at,*map(int,m.groups()))
    # Roundoff in the framebuffer's integer-ms interval must not pull an
    # opening/closing transition into a complete foreground window.
    selected=[dict(pid=p,**w) for lo,hi,p in intervals for w in windows
              if lo+1000<=w['start_us'] and w['end_us']<=hi]
    return dict(reclaim_yields=reclaim,scanout_backings=scanout_backings,layerhost_policies=layerhost_policies,
                cpu_vote_windows=cpu_windows,panel_samples=rates,settings_role_intervals=intervals,
                complete_settings_windows=selected,adjacent_large_free_records=frees)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path);p.add_argument('boot',type=UUID)
    p.add_argument('release',type=int,choices=(222,223,224,225,226))
    a=p.parse_args()
    uid=str(a.boot).upper();r=radios['assess'](a.capture,uid,a.release)
    nav=general['report'](a.capture,a.boot)
    runloop=runpy.run_path(str(out/'v223-render-work/verify-settings-runloop.py'))['analyze']
    hangs=runloop(a.capture,a.release,a.boot)
    clock=radios['clock']
    lines,_,_=clock['console'](a.capture,clock['common']['records_for'](a.capture),uid)
    governor=runpy.run_path(str(out/'v224-settings-work/report-governor.py'))
    pairs=governor['join'](nav['general'],governor['receipts'](lines))
    returns=runpy.run_path(str(out/'v225-settings-return/report-return.py'))['report'](a.capture,a.boot)
    pc=runpy.run_path(str(out/'v225-settings-sampler/symbols/report-general-pc.py'))
    symbol=pc['sym']
    prog=pc['report'](a.capture,a.boot,symbol['DSC'],[symbol['PREFS']])
    counters=runpy.run_path(str(out/'v226-intake/display-counters.py'))['analyze'](a.capture/f'v{a.release}-{uid}'/'timeline.tsv')
    print(json.dumps(dict(boot=uid,release=a.release,display_sample=counters,general_cpu_windows=pairs,
                         return_observations=returns,general_pc_samples=prog,
                         settings=nav,runloop=hangs,graphics=graphics(lines),radios=r),indent=2))
if __name__=='__main__':main()
