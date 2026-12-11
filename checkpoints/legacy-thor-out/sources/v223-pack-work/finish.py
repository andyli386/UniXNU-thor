"""Complete the approved pack as soon as the Rust build publishes its independently checked archive."""
from pathlib import Path
import subprocess,time,sys,fcntl
w=Path(__file__).resolve().parent;o=w.parent
lock=(w/'finish.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def ends(q):
    while not q.exists():time.sleep(2.5)
    if q.read_text().strip()!='0':raise ValueError(str(q))
for q in [w/'final-settings-stage.status',o/'v223-render-work/archive.status']:ends(q)
state=w/'metal-stage.status'
if not state.is_file():
    with (w/'metal-stage.log').open('w') as log:
        code=subprocess.call([sys.executable,'-IB',str(w/'integrate-metal.py')],stdout=log,stderr=subprocess.STDOUT)
    state.write_text(str(code)+'\n')
ends(state)
subprocess.run(['/bin/bash',w/'release.sh'],check=True)
