"""Summarize adjacent steady-route observations from one recovered Thor boot."""
from pathlib import Path
import argparse, collections, hashlib, json, math, re, statistics
from uuid import UUID
SCAN = re.compile(r'THOR SCANOUT V187: at_us=(\d+) touch_us=(\d+) state=([\w-]+) active=(\w+) fetch=(\w+) flush=(\w+) src=(\w+)/(\w+) auto=(\w+) frame=(\d+) te=(\w+) swap=(\d+) phase=(\d+) enqueued=(\d+) written=(\d+)(?: raster=(\d+) skipped=(\d+))?')
PHASE = ['unknown','queue-lock','queue-idle','deferred-clear','surface-reader','pace','panel-lock','compose','helper-lock','parallel-rows','join-helpers','finish','release-readers','retire','drop-surfaces']
PANEL = 0xb8000000
def scanrows(lines):
    for line in lines:
        for m in SCAN.finditer(line):
            try:
                val = [int(v,0) if v is not None and i!=2 else v for i,v in enumerate(m.groups())]
            except ValueError:
                continue
            yield dict(zip(('t','touch','state','active','fetch','flush','s0','s1','auto','frame','te','swap','phase','enq','written','raster','skip'), val))
def route(r):
    return r['state']=='sampled' and (r['active'],r['fetch'],r['flush'],r['s0'],r['s1'],r['auto'])==(2,0x30000,0,PANEL,PANEL,0x80000001)
def rates(pairs):
    if not pairs: return {'pairs':0}
    per_pair=[p['w']*1e6/p['dt'] for p in pairs]
    span=sum(p['dt'] for p in pairs); frames=sum(p['hw'] for p in pairs)
    done=sum(p['w'] for p in pairs); enq=sum(p['in'] for p in pairs)
    rnd=lambda x:round(x,3)
    result={'pairs':len(pairs),'observed_seconds':rnd(span/1e6),'physical_scans':frames,
      'hardware_hz':rnd(frames*1e6/span),'completed_swaps':done,'swap_hz':rnd(done*1e6/span),
      'enqueues':enq,'median_window_swap_hz':rnd(statistics.median(per_pair)),
      'peak_window_swap_hz':rnd(max(per_pair)), 'intervals_with_more_finishes_than_scans':sum(p['w']>p['hw'] for p in pairs)}
    if all(p['raster'] is not None for p in pairs):
        result.update(cpu_base_rasterized=sum(p['raster'] for p in pairs),cpu_base_skips=sum(p['skip'] for p in pairs))
    return result
def analyze(rows):
    pairs=[]; reject=collections.Counter()
    states=collections.Counter(r['state'] for r in rows)
    phases=collections.Counter(); continuity=[]
    for a,b in zip(rows,rows[1:]):
        dt=b['t']-a['t']
        if not 0<dt<=900_000: reject['sample_gap_or_reorder']+=1; continue
        if min(b[k]-a[k] for k in ('enq','written'))<0: reject['software_counter_reset']+=1; continue
        if b['state']=='no-new-write' and b['written']==a['written'] and b['swap']==a['swap'] and b['phase']==a['phase']:
            ph=b['phase']; key=PHASE[ph] if ph<len(PHASE) else str(ph)
            phases[key]+=1
            if b['enq']>b['written']:
                continuity.append({'t_us':b['t'],'phase':key,'swap':b['swap'],'pending':b['enq']-b['written']})
        if not route(a) or not route(b): reject['nonadjacent_or_incomplete_route']+=1; continue
        # Only an actual adjacent interval smaller than one second can be interpreted.
        # Modulo unwrap the 32-bit INTF counter, reject reset-shaped jumps > 180 Hz.
        hw=(b['frame']-a['frame']) & 0xffffffff
        if hw>math.ceil(dt*180/1e6): reject['nonphysical_hardware_delta']+=1;continue
        ra,bk=a['raster'],b['raster']
        rd=sd=None
        if ra is not None and bk is not None:
            rd,sd=bk-ra,b['skip']-a['skip']
            if min(rd,sd)<0: reject['raster_counter_reset']+=1; continue
        pairs.append({'dt':dt,'hw':hw,'in':b['enq']-a['enq'],'w':b['written']-a['written'],'raster':rd,'skip':sd,
                      't0':a['t'],'t1':b['t'],'fresh_touch':a['t']<b['touch']<=b['t']})
    return {'records':len(rows),'state_counts':states,'rejected_intervals':reject,'same_route':rates(pairs),
        'same_route_new_input_in_interval':rates([p for p in pairs if p['fresh_touch']]),
        'no_new_write_same_swap_and_phase_intervals':phases,'no_new_write_with_pending':continuity,
        'last_records':rows[-6:],'physical_unique_frames':None,'panel_release_proven':False}
def report(path):
    m=re.fullmatch(r'v(\d+)-([0-9a-fA-F-]{36})',path.parent.name)
    if path.name!='timeline.tsv' or not m: raise ValueError('Select a versioned, per-boot timeline.tsv')
    boot=str(UUID(m[2])).upper()
    data=path.read_bytes()
    result=analyze(list(scanrows(data.decode(errors='replace').splitlines())))
    return dict(boot=boot,release=int(m[1]),timeline_sha256=hashlib.sha256(data).hexdigest(),**result)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('timeline',type=Path)
    print(json.dumps(report(ap.parse_args().timeline),indent=2,ensure_ascii=False))
