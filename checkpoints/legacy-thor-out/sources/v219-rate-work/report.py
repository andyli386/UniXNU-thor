"""Compare only operations tied to a single boot, a UI role and published panel counters."""
from pathlib import Path
import csv, statistics, collections,json,re
p=Path(__file__).resolve().parent
all_results={}
for name,rate,edge in [('v217',p.parent/'v218-rate-work',p.parent/'v218-transition-work'),('v218',p,p)]:
    counts=json.loads((rate/'counters.json').read_bytes())
    wins=json.loads((edge/name/'return-windows.json').read_bytes())
    assert wins['uuid']==(rate/'boot.txt').read_text().strip()
    bounded=counts['confirmed_returns'];apps=collections.defaultdict(list)
    for i,w in bounded.items():
        assert wins['windows'][str(i)][0]==w['app']
        apps[w['app']].append(w)
    def rates(windows):
        if not windows:return {}
        writes=sum(w['writes'] for w in windows)
        t=sum(w['end_us']-w['start_us'] for w in windows)*1e-6
        return dict(count=len(windows),seconds=round(t,4),writes=writes,rate=round(writes/t,2))
    samples=wins['samples']
    apps={a:rates(v) for a,v in apps.items()}
    def read(n):return list(csv.DictReader((edge/name/n).open())) if (edge/name/n).exists() else []
    def stats(rows,k):
        seq=sorted(float(r[k]) for r in rows if r.get(k) not in (None,''))
        if not seq:return None
        return [len(seq),round(min(seq),3),round(statistics.median(seq),3),round(max(seq),3)]
    launch=read('launch.csv');phase=read('named-physical.csv')
    byname=collections.defaultdict(list)
    for row in phase:
        if row.get('up_write_ms'):byname[row['bundle']].append([float(row[k]) for k in ('up_prepare_ms','up_animate_ms','up_enqueue_ms','up_write_ms')])
    slow=[r for r in samples if 40<=r[4]<90]
    c=counts['comparison'][name]
    all_results[name] = dict(boot=wins['uuid'], near=c['near'], panel=c['dpu'], total=rates(list(bounded.values())),returns=apps,
        scrolls=[round(w['observed_writes_s'],2) for w in counts['confirmed_icon_scroll'].values()], changed_intervals=len(samples),
        forty_to_ninety=len(slow), above_90=sum(r[4]>=90 for r in samples),examples=slow[:6],
        launch={k:stats(launch,k) for k in ['up_launch','up_animate','up_transaction','launch_animate']},
        phase={k:stats(phase,k) for k in ['up_prepare_ms','prepare_animate_ms','up_animate_ms','up_write_ms']},physical=byname)
def both(w):return set(all_results['v217'][w]) & set(all_results['v218'][w])
common=sorted(both('returns'))
for n,v in all_results.items():
    data=[v['returns'][a] for a in common]
    if data:v['same_apps_by_window']={'apps':common,'seconds':sum(d['seconds'] for d in data),'writes':sum(d['writes'] for d in data),'rate':sum(d['writes'] for d in data)/sum(d['seconds'] for d in data)}
(p/'summary.json').write_text(json.dumps(all_results,ensure_ascii=False,indent=2)+'\n')
for k in ('panel','near','total','returns','scrolls','forty_to_ninety','above_90','changed_intervals','launch','phase','physical','same_apps_by_window','examples'):
 print(k)
 for n,v in all_results.items():print(n, v.get(k))
