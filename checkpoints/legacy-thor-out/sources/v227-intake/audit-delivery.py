"""Compare equal-duration presenter reports and stage evidence within one verified boot."""
import json
import re
import statistics
import sys
from pathlib import Path

def describe(values):
    if not values:
        return {'n': 0}
    ordered = sorted(values)
    return {'n': len(values), 'min': round(ordered[0],3), 'p50': round(statistics.median(ordered),3), 'p95': round(ordered[(len(ordered)*95+99)//100-1],3), 'max': round(ordered[-1],3)}

def read(path):
    lines = path.read_text().splitlines()
    composer = {int(m[1]) for line in lines
                if (m := re.search(r'THOR GPU V183: owner=backboardd .*?last_pid=(\d+)', line)) and int(m[1])}
    panes, waits, polls, phases, copies, release = [], [], [], [], [], []
    rates = re.compile(r'MiniIOMobileFramebuffer: (\d+) frames in (\d+) ms .*?, (\d+) us each in the driver, after (\d+) us waiting for the GPU.*?; (\d+) swaps waited for the frame before, (\d+) gave up; (\d+) swaps came a refresh late themselves')
    for line in lines:
        stamp, text=line.split('\t',1)
        fields=dict(re.findall(r'([a-zA-Z_]+)=(\d+)(?=\s|$)',text))
        if found:=rates.search(text):
            n,ms,draw,ready,held,lost,late=map(int, found.groups())
            if 4500<=ms<=5500 and n:
                panes.append(dict(end_us=int(stamp),n=n,ms=ms,fps=n*1000/ms,early_stage_late=late,held=held,gave_up=lost,draw_us=draw,ready_us=ready))
        if 'PONG GPU WAIT V167: pid=' in text and int(fields.get('pid',-1)) in composer and 'request_ns=0 ' in text:
            f=dict(re.findall(r'(\w+)=(\d+)', text))
            if int(f['first_poll_us'])>=int(f['submit_us'])>0:
                polls.append((int(f['first_poll_us'])-int(f['submit_us']))/1000)
        if 'PONG TOUCH FRAME: ' in text:
            f={k:int(fields[k]) for k in ['enqueue_us','ready_us','start_us','done_us']}
            if 0<f['enqueue_us']<=f['ready_us']<=f['start_us']<=f['done_us']:
                waits.append((f['ready_us']-f['enqueue_us'])/1000)
                copies.append((f['done_us']-f['start_us'])/1000)
        if '[gpu phase]' in text and int(fields.get('pid',-1)) in composer:
            n=int(fields['hw'])
            if n:
                phases.append(dict(hw=n,gpu_ms=round(int(fields['gpu_total_us'])/(1000*n),3),gpu_max_ms=int(fields['gpu_max_us'])/1000,queue_max_ms=int(fields['queue_max_us'])/1000))
        if 'PONG GPU MEM FREE DETAIL: pid=' in text and int(fields.get('pid',-1)) in composer:
            if int(fields['bytes']) >= 16*(1<<20):
                release.append(dict(bytes=int(fields['bytes']),drain=int(fields['drain_us']),unwire=int(fields['unwire_us']),vm=int(fields['vm_us']) if 'vm_us' in fields else None))
    return dict(boot=path.parent.name,composer_pids=sorted(composer),qualifying_5s=len(panes),five_second_completed_per_s=describe([v['fps'] for v in panes]),last_window=panes[-1] if panes else None,
                sample_touch_enqueue_to_ready_ms=describe(waits),sample_touch_cpu_copy_ms=describe(copies),sample_success_first_poll_after_submit_ms=describe(polls),
                hardware_phase_windows=phases,large_release_unwire_ms=describe([d['unwire']/1000 for d in release]),large_release_vm_ms=describe([d['vm']/1000 for d in release if d['vm'] is not None]))
if __name__=='__main__':
    path=Path(sys.argv[1])
    if path.name!='timeline.tsv' or not re.fullmatch(r'v\d+-[A-Fa-f0-9-]{36}',path.parent.name):
        raise ValueError('Expected the timeline of one recovered boot')
    print(json.dumps(read(path),indent=2))
