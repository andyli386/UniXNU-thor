from pathlib import Path
import collections,json,runpy,re,sys
p=Path(__file__).resolve().parent
cap=Path(sys.argv[1])
data=json.loads((cap/'manifest.json').read_bytes())['volumes']['Data']
boot=data['app_diagnostics_darwin_boot']
com=runpy.run_path('v204-freeze-repair-final/verify-captured-trial.py')
all_lines=[]
for f in data['files']:
 if '/PongMotion-' in f['path']:
  all_lines.extend(l for l in com['recovered'](cap,f).decode(errors='replace').splitlines() if 'boot='+boot in l)
unique=list(dict.fromkeys(all_lines))
(p/'cadence-receipts.txt').write_text('\n'.join(unique)+'\n')
print('unique,target',len(unique),sum(' cadence samples=' in l for l in unique))
for l in unique:
 if 'cadence samples=' in l or 'cadence_hook' in l or 'link identity' in l:print(l)
