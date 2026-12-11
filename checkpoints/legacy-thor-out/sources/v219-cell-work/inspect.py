from pathlib import Path
import json,runpy,sys
work=Path(__file__).resolve().parent; out=work.parent; d=Path(sys.argv[1])
manifest=json.loads((d/'manifest.json').read_text())
boot=manifest['volumes']['Data']['app_diagnostics_darwin_boot']
assert (d/'capture.status').read_text().strip()=='0'
channel=runpy.run_path(str(out/'v218-unified/verify-channel-receipt.py'))
clock=channel['v209']['clock']
lines,latest,later=clock['console'](d,clock['common']['records_for'](d),boot)
assert latest and set(latest.values())=={boot} and not later
pas=channel['v209']['pas_verify'](lines)
ver=channel['v209']['report_lines'](lines,boot)
cell=channel['analyze'](lines,ver)
for fn,obj in [('pas',pas),('version',ver),('cell',cell)]:
 (work/(fn+'.json')).write_text(json.dumps(dict(obj,boot=boot),indent=2)+'\n')
print('BOOT',boot,'console_span',lines[0][0],lines[-1][0])
print('channel',json.dumps(cell),flush=True)
print('PAS',json.dumps({k:v for k,v in pas.items() if not k.startswith('shutdown_attempt') and ('confirm' in k or k in ('auth','aoss_off','ready','stop_ack','stop_clear','shutdown'))}),flush=True)
print('first and last shutdown attempts: ',pas.get('shutdown_attempts',[])[:1],pas.get('shutdown_attempts',[])[-1:])
for t,l in lines:
 if ('PAS4 PROBE:' in l or 'PAS4 V187:' in l or 'THOR IPCRTR' in l or 'THOR QRTR' in l or 'THOR GLINK V209:' in l or 'probe-stop' in l or 'probe-ready' in l) and 'state=submit cmd=6' not in l and 'cmd=6 smc=' not in l:
  print(f'{t/1e6:.6f}',l)
print('application marks')
marks=[(t,l) for t,l in lines if 'podcast' in l.lower()]
for t,l in marks[:10]+marks[-10:]:print(f'{t/1e6:.6f}',l[:240])
print('console last entries')
for t,l in lines[-12:]:print(f'{t/1e6:.6f}',l[:210])
