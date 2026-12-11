"""Report a single boot's kernel receipts, with original clock-qualified event times."""
import argparse,json,re,runpy
from pathlib import Path
own=Path(__file__).resolve().parent
base=own.parent
ap=argparse.ArgumentParser()
ap.add_argument('capture',type=Path)
args=ap.parse_args()
root=args.capture.resolve()
manifest=json.loads((root/'manifest.json').read_bytes());boot=manifest['volumes']['Data']['app_diagnostics_darwin_boot']
assert (root/'capture.status').read_text().strip()=='0' and manifest['verified_zero_writes']
clock=runpy.run_path(str(base/'v206-cadence/console-clock.py'))
c,latest,later=clock['console'](root,clock['common']['records_for'](root),boot)
assert len(latest)==2 and set(latest.values())=={boot} and not later
(own/'console.tsv').write_text(''.join(f"{t}\t{s}\n" for t,s in c))
patterns={'spare':r'PONG GPU (?:DEMAND SPARE|PREWARM)', 'alloc':r'PONG GPU MEM: alloc backboardd .*bytes=67108864 ', 'map64':r'PONG GPU MEM: map backboardd .*bytes=67108864 ', 'prep64':r'PONG GPU BO PREP: bytes=67108864 ', 'fence':r'THOR GPU V183:|PONG GPU WAIT V167:', 'producer':r'PONG GPU PRODUCER|PONG FB V181 WATCH:', 'fb':r'PONG TOUCH FRAME:|THOR SCANOUT V187:', 'issues':r'panic\(cpu|watchdog timeout|GPU FAULT|gpu fault|SMMU FAULT|ring timeout|fence timeout|GPU HANG|stalled pipe', 'input':r'Pong Touch: edge ', 'released':r'PONG GPU MEM FREE DETAIL:'}
summary={'boot':boot,'capture':str(root),'start_us':c[0][0],'end_us':c[-1][0],'series':{}}
for cat,pat in patterns.items():
 series=[(t,s) for t,s in c if re.search(pat,s)]
 summary['series'][cat]={'count':len(series),'last':series[-1] if series else None}
 (own/(cat+'.tsv')).write_text(''.join(f"{t}\t{s}\n" for t,s in series))
print(json.dumps(summary,indent=1))
