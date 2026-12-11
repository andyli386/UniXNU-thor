from pathlib import Path
import runpy,subprocess,tempfile,uuid
d=Path(__file__).resolve().parent
read=runpy.run_path(str(d.parents[1]/'v210-app-stall/read-stall-events.py'))['read_events']
boot=str(uuid.uuid4()).upper()
with tempfile.TemporaryDirectory(dir=d) as td:
 p=Path(td);exe=p/'witness'
 subprocess.run(['xcrun','--sdk','macosx','clang','-fblocks','-Wall','-Wextra','-Werror',str(d/'cross-process.c'),'-o',str(exe)],check=True)
 subprocess.run([str(exe),str(p),boot],check=True,timeout=10)
 entries={}
 for role in ['runningboardd','SpringBoard','backboardd']:
  info,rows=read(p/('ThorStall-'+role+'.bin'),role,boot)
  assert len(rows)==1 and not info['invalid_slots'];entries[role]=dict(x.split('=',1) for x in rows[0]['line'].split()[1:])
 src=entries['runningboardd']; assert src['stage']=='down' and int(src['down_us'])>0
 for role in ['SpringBoard','backboardd']:
  row=entries[role];assert row['stage']=='worker-alive' and row['down_us']==src['down_us'] and int(row['sample_us'])>=int(row['down_us'])
 print('PASS real Darwin notification state, producer plus two independently scheduled child processes, three recovered TSJ files, matching down time and boot UUID')
