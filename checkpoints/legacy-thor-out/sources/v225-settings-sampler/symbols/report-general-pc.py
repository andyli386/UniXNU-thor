"""Read only validated capture data and symbolize matched Settings General transitions."""
import argparse
import json
import re
import runpy
from pathlib import Path
from uuid import UUID

here = Path(__file__).resolve().parent
nav = runpy.run_path(str(here.parents[1]/'v224-settings-work/report-general.py'))
sym = runpy.run_path(str(here/'symbolize.py'))
uid = r'(?:[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12})'
pair = rf'(?:-|{uid}\+[0-9a-f]{{1,8}})'
record = re.compile(rf'Trace tapPC225 id=(\d+) ui=(\d+) w=(\d+) push=(\d+) n=([12]) first=(\d+) last=(\d+) pc=({pair}) lr=({pair})')

def collect(lines):
    receipts = {}
    for _, line in lines:
        matched = nav['setting'].fullmatch(line)
        if not matched or not matched[2].startswith('Trace tapPC225 '):
            continue
        parsed = record.fullmatch(matched[2])
        if parsed is None:
            raise ValueError('malformed tapPC225 receipt')
        ident, touch, window, push, n, first, last = map(int,parsed.groups()[:7])
        if not (0 < touch <= window <= first <= last < push and last-window <= 350000):
            raise ValueError('invalid tapPC225 interval')
        key = (int(matched[1]),ident,touch,window,push,n)
        row = (first,last,parsed[8],parsed[9])
        if key in receipts and receipts[key] != row:
            raise ValueError('conflicting tapPC225 samples')
        receipts[key] = row
    return receipts

def join(events, native, receipts):
    result = []
    for event in events:
        physical, window = event.get('up_us'), event.get('window_cpu')
        entry = dict(pid=event['pid'],tid=event['tid'],up_us=physical,samples=[])
        result.append(entry)
        if not physical or not window:
            continue
        push = window['push_us']
        matches = {x[6] for x in native if x[0:3] == (event['pid'],event['tid'],push) and x[4]=='push'}
        if len(matches) != 1:
            continue
        key = (event['pid'],matches.pop(),physical,window['window_us'],push)
        for n in (1,2):
            receipt = receipts.get(key+(n,))
            if receipt is None:
                continue
            first,last,pc,lr=receipt
            def query(reg, label):
                return None if label == '-' else sym['sample'](reg+':'+label.replace('+',':'))
            entry['samples'].append(dict(n=n,first_us=first,last_us=last,
                                         pc=query('PC',pc),lr=query('LR',lr)))
    return result

def report(capture, boot, dsc, binaries):
    verified = nav['report'](capture, boot)
    records = nav['common']['records_for'](capture)
    lines, _, _ = nav['clock']['console'](capture, records, str(boot).upper())
    receipts = collect(lines)
    general = join(verified['general'],nav['timing'](lines)[1],receipts)
    samples = [s for e in general for s in e['samples']]
    queries = list(dict.fromkeys(s[reg] for s in samples for reg in ('pc','lr') if s[reg]))
    answers = sym['resolve'](dsc,binaries,queries) if queries else []
    by_key = dict(zip(queries,answers,strict=True))
    for point in samples:
        for reg in ('pc','lr'):
            point[reg] = by_key.get(point[reg])
    return dict(boot=verified['boot'],observed_sample_records=len(receipts),general=general)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('capture',type=Path)
    ap.add_argument('boot',type=UUID)
    ap.add_argument('--dsc',type=Path,default=sym['DSC'])
    ap.add_argument('--macho',type=Path,action='append',default=[])
    args=ap.parse_args()
    binaries=args.macho + ([sym['PREFS']] if sym['PREFS'].is_file() else [])
    print(json.dumps(report(args.capture.resolve(),args.boot,args.dsc,binaries),indent=2))
