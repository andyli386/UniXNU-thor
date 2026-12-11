"""Read one recovered boot timeline. Keep panel scan, frame delivery and cache costs separate."""
import argparse, collections, json, re
from pathlib import Path
from uuid import UUID

def analyze(path):
    match = re.fullmatch(r'v(\d+)-([0-9a-fA-F-]{36})', path.parent.name)
    if path.name != 'timeline.tsv' or not match:
        raise ValueError('Select a versioned, per-boot timeline.tsv')
    release = int(match[1])
    boot = str(UUID(match[2])).upper()
    lines = path.read_text(errors='replace').splitlines()
    surfaces = {}
    imports = {}
    enrolled = set()
    phase_rows = collections.defaultdict(list)
    pres = []
    startup_modes = []
    dpu = []
    swapped = set()
    evidence = collections.defaultdict(list)
    rx = re.compile(r'\[gpu phase\] slot=\d+ pid=(\d+) publish calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ acquire calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ hw=(\d+) missing=\d+ queue_total_us=\d+ queue_max_us=\d+ gpu_total_us=(\d+)')
    for line in lines:
        if '\t' not in line:continue
        stamp, line = line.split('\t',1)
        if m:=re.search(r'PONG GPU\[(\d+)\]: .*handoff surface import sid=(\d+) host_va=(0x[0-9a-f]+).* bytes=(\d+) width=(\d+) height=(\d+) row=(\d+)',line):
            if tuple(map(int,m.group(5,6)))==(1440,3200):
                surfaces[int(m[1]),int(m[3],16),int(m[4])]={'sid':int(m[2]),'pitch':int(m[7])}
        if m:=re.search(r'PONG GPU (LARGE IMPORT|FULLSCREEN ENROLL): pid=(\d+) handle=(\d+) host=(0x[0-9a-f]+) iova=(0x[0-9a-f]+) bytes=(\d+)(.*)',line):
            key=(int(m[2]),int(m[4],16),int(m[6]))
            if m[1]=='LARGE IMPORT':imports[key]=(int(m[3]),int(m[5],16))
            elif 'exact=1' in m[7]:enrolled.add((key,int(m[3]),int(m[5],16)))
        if m:=rx.search(line):phase_rows[int(m[1])].append(tuple(map(int,m.groups()[1:])))
        if m:=re.search(r'THOR DSI 120: hardware frames=(\d+) elapsed_us=(\d+) refresh_tenths=\d+',line):
            n,us=map(int,m.groups())
            if us:startup_modes.append(round(n*1.e6/us,2))
        if 'THOR SCANOUT V187:' in line and 'state=sampled' in line and 'active=0x2 ' in line:
            fields=dict(re.findall(r'(\w+)=(\d+)(?=[ /]|$)',line))
            if 'at_us' in fields and 'frame' in fields:dpu.append((int(fields['at_us']),int(fields['frame'])))
        if m:=re.search(r'THOR SCANOUT BACKING V224: sid=(\d+) ',line):
            swapped.add(int(m[1]))
        if m:=re.search(r'MiniIOMobileFramebuffer: (\d+) frames in (\d+) ms .*?, (\d+) us each in the driver, after (\d+) us waiting for the GPU',line):
            frames,ms,copy,wait=map(int,m.groups())
            if 4500<=ms<=5500:pres.append((frames*1000/ms,copy,wait))
        for tag in ('THOR PAS1 V226:', 'THOR ADSP FW V226:', 'THOR BATTERY V226:', 'THOR WLAN V226:', 'THOR UIM V226:', 'THOR DPU V226 PP_DONE:'):
            if tag in line: evidence[tag].append(dict(time_us=int(stamp),record=line.split(tag,1)[1].strip()))
    scanout={key:value for key,value in surfaces.items() if value['sid'] in swapped}
    pids={pid for pid,host,size in scanout}
    scans=[(n1-n0,t1-t0) for (t0,n0),(t1,n1) in zip(dpu,dpu[1:]) if 0<t1-t0<=1500000 and 0<n1-n0<200]
    rows=[row for pid in pids for row in phase_rows[pid]]
    sm=list(map(sum,zip(*rows))) if rows else [0]*8
    safe=lambda x,y:round(x/y,4) if y else None
    peak=max(pres) if pres else None
    return {'boot':boot,'release':release,'startup_dsi_hz':startup_modes,'dpu_pairs':len(scans),'hardware_hz':safe(sum(i for i,j in scans)*1e6,sum(j for i,j in scans)),
         'windows_around_5s':len(pres),'best_writes_per_second':round(peak[0],2) if peak else None,'copy_and_wait_us_in_best':list(peak[1:]) if peak else None,
         'matching_gpu_pids':sorted(pids),'cache_windows':len(rows),'publish_calls':sm[0],'publish_mib':safe(sm[1]/2**20,sm[0]),'publish_ms':safe(sm[2]/1000,sm[0]),
         'acquire_calls':sm[3],'acquire_mib':safe(sm[4]/2**20,sm[3]),'acquire_ms':safe(sm[5]/1000,sm[3]),'gpu_ms':safe(sm[7]/1000,sm[6]),
         'surface_enrollment':[dict(pid=k[0],bytes=k[2],**v,confirmed=(k,*imports[k]) in enrolled if k in imports else None) for k,v in scanout.items()],
         'kernel_evidence':evidence}
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('timeline',type=Path)
    print(json.dumps(analyze(ap.parse_args().timeline),indent=2,ensure_ascii=False))
