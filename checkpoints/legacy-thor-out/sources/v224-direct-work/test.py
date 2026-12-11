from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
t=(p/'scanout-backing.inc').read_text().split('\nstatic void\nthorRecordScanoutBacking')[0]
(p/'test.cpp').write_text((p/'test-head.inc').read_text()+t+'\n'+(p/'test-cases.inc').read_text())
subprocess.run(['clang++','-std=c++17','-Werror','-Wall','-Wextra',str(p/'test.cpp'),'-o',str(p/'test')],check=True)
subprocess.run([str(p/'test')],check=True)
