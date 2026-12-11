from pathlib import Path
import json
import re

base = Path(__file__).resolve().parent
path, = sorted(base.parent.glob('recovery-v219-history-*/v219-timeline.tsv'))
panel = []
segments = []
all_frames = {}
avg = []
for line in path.read_text().splitlines():
    if 'THOR SCANOUT V187:' in line and 'state=sampled' in line:
        fields = dict(re.findall(r'(\w+)=(\S+)', line))
        panel.append({k: int(fields[k]) for k in ['at_us','frame','written','enqueued','swap']})
    if 'PONG TOUCH FRAME: ' in line:
        fields = dict(re.findall(r'(\w+)=(\S+)', line))
        row = (int(fields['swap']),int(fields['done_us']),fields['fp'])
        if row[0] in all_frames:
            assert row == all_frames[row[0]]
            continue
        if not segments or segments[-1][-1][0] + 1 != row[0] or not 0 < row[1] - segments[-1][-1][1] < 100000:
            segments.append([])
        segments[-1].append(row)
        all_frames[row[0]]=row
    if ' frames in ' in line:
        avg.append(line)
def characterize(rows):
    us = rows[-1][1] - rows[0][1]
    nchange = sum(a[2]!=b[2] for a,b in zip(rows,rows[1:]))
    return dict(first=rows[0][0],last=rows[-1][0],start_us=rows[0][1],end_us=rows[-1][1],frames=len(rows),ratio_intervals_per_second=round((len(rows)-1)*1e6/us,2),changed_fingerprint_intervals=nchange,sample_changes_per_second=round(nchange*1e6/us,2))
def window(first,last):
    a,b=panel[first],panel[last]
    return {'first':a,'last':b,'panel_hz':round((b['frame']-a['frame'])*1e6/(b['at_us']-a['at_us']),2),'written_hz':round((b['written']-a['written'])*1e6/(b['at_us']-a['at_us']),2)}
result=dict(raw_source=str(path),five_second_windows=avg,hardware_window=window(0,-1),last_two_intervals=window(-3,-1),intervals=[window(i,i+1) for i in range(len(panel)-1)],longest_contiguous_receipt_windows=[characterize(rows) for rows in sorted(segments,key=len,reverse=True)[:4] if len(rows)>1])
(base/'display-window.json').write_text(json.dumps(result, indent=2)+'\n')
for s in ('hardware_window','last_two_intervals','longest_contiguous_receipt_windows','five_second_windows'):
    print(s,result[s])
