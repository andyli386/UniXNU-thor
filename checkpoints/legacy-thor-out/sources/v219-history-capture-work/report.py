import json,runpy,sys,uuid
from pathlib import Path
work=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
m=json.loads((root/'manifest.json').read_bytes())
assert m['verified_zero_writes'] and (root/'capture.status').read_text().strip()=='0'
inv=runpy.run_path(str(work/'history.py'))['inventory'](root,m['volumes']['Data']['files'])
(root/'console-history.json').write_text(json.dumps(inv,indent=2)+'\n')
target=inv['confirmed_v219']
if not target:
    print('Read-only capture completed. No unique corroborated v219 session; see console-history.json.')
else:
    clock=runpy.run_path(str(work.parent/'v206-cadence/console-clock.py'))
    records=clock['common']['records_for'](root)
    fr=runpy.run_path(str(work.parent/'v210-app-stall/freeze-evidence.py'))['report'](root,target)
    (root/'v219-freeze-evidence.json').write_text(json.dumps(fr,indent=1)+'\n')
    try:
        rows,latest,later=clock['console'](root,records,target)
    except ValueError as e:
        print('Cannot reconstruct calibrated clock:',e)
    else:
        (root/'v219-timeline.tsv').write_text(''.join(f'{t}\t{s}\n' for t,s in rows))
        print('v219',target,'lines',len(rows),'subsequent boots',later)
    print('Freeze evidence selected',target,len(fr['events']),'journal records.')
