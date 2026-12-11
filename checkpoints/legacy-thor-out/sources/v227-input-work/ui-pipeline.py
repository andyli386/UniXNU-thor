"""Summarize exact input deliveries and task roles from a validated Thor trace."""
import argparse,collections,hashlib,json,math,re,statistics
from pathlib import Path
def metrics(values):
    if not values:return None
    s=sorted(values)
    return dict(count=len(s),minimum=s[0],p50=statistics.median(s),
                p95=s[math.ceil(.95*len(s))-1],maximum=s[-1])
def analyze(capture,release,settings):
    manifest=json.loads((capture/'manifest.json').read_text())
    assert (capture/'capture.status').read_text().strip()=='0' and manifest['verified_zero_writes']
    known=json.loads((capture/'console-history.json').read_text())['corroborated_v'+str(release)]
    assert len(known)==1,known
    boot=known[0]
    rows=[(int(at),line) for at,line in (p.split('\t',1) for p in (capture/f'v{release}-{boot}'/'timeline.tsv').read_text().splitlines())]
    f=lambda line:dict(re.findall(r'(\w+)=([^ ]+)',line))
    edges={}; health=[];cpu=[];roles=[];overflow=[];controller=[]
    for at,line in rows:
        fields=f(line)
        if 'Pong Touch: edge ' in line and fields.get('sent')=='1':
            t=int(fields['event_us']); edges[t]={'observed_us':t,'logged_us':at,'type':int(fields['type']),
                'id':int(fields['contact']),'queue_us':int(fields['queue_max_us']),'dispatch_us':int(fields['dispatch_max_us'])}
        if 'Pong FTS HEALTH V171:' in line:health.append(fields)
        if 'Pong FTS: timing slow_loops=' in line:controller.append(fields)
        if 'Pong input overflow:' in line:overflow.append(dict(at_us=at,record=line))
        if 'THOR CPU V224: touch_' in line:cpu.append(fields)
        if line.startswith('THOR APP ROLE V205: '):roles.append(fields)
    nav=json.loads(settings.read_text())
    if 'settings' in nav:nav=nav['settings']
    assert nav['boot']==boot
    n=[]
    for e in nav['general']:
        cpu_window=e.get('window_cpu')
        n.append(dict(pid=e['pid'],touch=e['touch'],up_us=e['up_us'],up_to_receive_us=e['up_to_receive_us'],
            receive_to_push_us=e['receive_to_push_us'],main_cpu_us=cpu_window['main_cpu_us'] if cpu_window else None,
            push_to_appearing_us=e['view_is_appearing_us']-e['push_us'] if e['view_is_appearing_us'] else None,
            first_visible_general_pixel_us=e['first_visible_general_pixel_us'],edge=edges.get(e['up_us'])))
    return dict(boot=boot,source_sha256=hashlib.sha256((capture/f'v{release}-{boot}'/'timeline.tsv').read_bytes()).hexdigest(),
        edge_queue_us=metrics([e['queue_us'] for e in edges.values()]),edge_dispatch_us=metrics([e['dispatch_us'] for e in edges.values()]),
        delivered_down=sum(e['type']==1 for e in edges.values()),delivered_up=sum(e['type']==3 for e in edges.values()),
        bounded_edge_logs=len(edges),last_controller_health=health[-1] if health else None,
        controller_last_periodic=controller[-1] if controller else None,overflow_receipts=overflow,settings=n,
        ep_ss_windows=len(cpu),reported_min_cap_triplets=dict(collections.Counter(x['min_cap_khz'] for x in cpu)),
        saturated_at_minimum_for_big_and_prime=sum(min(map(int,x['load'].split('/')[1:]))==100 and
            x['peak_khz'].split('/')[1:]==['633600','921600'] for x in cpu),
        weather_foreground=[dict(**r,preceding_sent_edge=max((e for t,e in edges.items() if t<=int(r['at_us'])),key=lambda e:e['observed_us'],default=None))
            for r in roles if r['name']=='Weather' and r['foreground']=='1'])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('release',type=int);p.add_argument('settings',type=Path)
    a=p.parse_args(); print(json.dumps(analyze(a.capture,a.release,a.settings),indent=2))
