from pathlib import Path
import subprocess,json
p=Path(__file__).resolve().parent
s=(p/'submission-v3.mm').read_text().replace(' dispatch_group_async(commit,q,^{[b commit];});',''' auto racing=dispatch_semaphore_create(0),admit=dispatch_semaphore_create(0); auto others=dispatch_group_create();
 for(int j=0;j<8;j++)dispatch_group_async(commit,q,^{dispatch_semaphore_signal(racing);dispatch_semaphore_wait(admit,DISPATCH_TIME_FOREVER);[b commit];});
 for(int j=0;j<8;j++)assert(got(racing,2000));
 for(int j=0;j<8;j++)dispatch_semaphore_signal(admit);''').replace(' assert(got(stop,2000));assert(b.committed);',''' assert(got(stop,2000));assert(b.committed);
 for(int j=0;j<8;j++)dispatch_group_async(others,q,^{[b commit];});
 assert(done(others,2000));assert(gCommits==1);''')
s=s.replace(' assert(cleanups==1);',' assert(gCommits==1);assert(cleanups==1);')
f=p/'duplicate.mm';f.write_text(s);exe=p/'duplicate'
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-fobjc-arc','-fblocks','-Wall','-Werror','-Wno-unused-parameter','-Wno-unused-private-field','-fsanitize=address,undefined','-framework','Foundation','-framework','Metal',f,'-o',exe],check=True)
for i in range(5):
 for n in range(8):subprocess.run([exe,'1',str(i)],timeout=7,check=True)
(p/'duplicate-results.json').write_text(json.dumps({'scenarios':5,'iterations_each':8,'simultaneous_callers':8,'repeat_calls_in_preflight':8,'expected_commit':1,'expected_cleanup':1,'scheduled_waiters':2,'completed_waiters':2})+'\n')
