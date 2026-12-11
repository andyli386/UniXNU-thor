"""Recover same-boot tracev3 public records for Weather focus transitions, preserving time ranges and observed gaps."""
import collections, json, re, os,sys
from pathlib import Path
import tempfile, uuid
work=Path(__file__).resolve().parent
o=work.parent
cap=next(o.glob('recovery-v226-history-*'))
boot=json.loads((work/'capture-v226.json').read_text())['boot']
s=(o/'v221-graphics-work/decode-v220.py').read_text()
start=s.index('work=');end=s.index('fn=ctypes')
s=s[:start]+'work=Path('+repr(str(work))+')\ncapture=Path('+repr(str(cap))+')\ntarget=uuid.UUID('+repr(boot)+').bytes\n'+s[end:]
s=s.replace('unified-app-rows.tsv','weather-oslogs.tsv')
s=s.replace('if pid not in windows:continue','if pid is None:continue').replace('inside=any(start<=t<=end for start,end in windows[pid])','inside=t>=1040')
s=s.replace('    if strings:', '    if not strings or t<900:continue\n    if strings:')
s=s.replace('for term in ("astc","iosurface","metal","pixel format","stride","pipeline","fallback","shader","drawable","render","texture","compressed","corrupt","decode","software"):', 'for term in ("weather","frontmost","activated","background","foreground","icon press","focus state","snapshot"):')
with (work/'weather-decode.json').open('w') as report:
    saved=sys.stdout;sys.stdout=report
    try:exec(s,{'__file__':__file__,'__name__':'__main__'})
    finally:sys.stdout=saved
