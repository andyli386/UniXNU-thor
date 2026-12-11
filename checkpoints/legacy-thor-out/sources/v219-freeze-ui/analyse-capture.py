from pathlib import Path
import subprocess as sp,json
import sys
p=Path(__file__).resolve().parent
base=p.parent
cap=Path(sys.argv[1]).resolve()
for name,script in [('report','examine'),('crashes','crashes')]:
 with (p/(name+'.log')).open('w') as dest:sp.run([sys.executable,'-IB',str(p/(script+'.py')),str(cap)],cwd=base,stdout=dest,stderr=dest,check=True)
(p/'status').write_text('0\n')
