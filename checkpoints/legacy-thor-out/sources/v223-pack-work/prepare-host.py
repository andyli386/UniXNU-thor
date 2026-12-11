"""Register immutable input paths and verify a v223 boot after an intervening legacy restart."""
from pathlib import Path
import hashlib,json,shutil,difflib,subprocess,sys,tempfile,runpy
o=Path(__file__).resolve().parents[1];w=o/'v223-history-work';r=o/'v223-unified';b=o/'v222-unified';p=r/'prepare'
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def cp(s,d):
    d.parent.mkdir(exist_ok=True,parents=True);shutil.copy2(s,d)
prev=json.loads((b/'prepare/evidence/recovery-host-inputs.json').read_bytes())
for name,want in prev.items():
    assert sha(b/'prepare'/name)==want
    cp(b/'prepare'/name,p/name)
for name in ['history.py','prepare.py','check.py','report.py','capture-history.sh','check.log']:
    cp(w/name,p/'recovery-recipe'/w.name/name)
cp(w/'history.py',p/'recovery-reader/history_v223.py')
idx={str(f.relative_to(p)):sha(f) for k in ('recovery-reader','recovery-recipe') for f in sorted((p/k).rglob('*')) if f.is_file()}
(p/'evidence/recovery-host-inputs.json').write_text(json.dumps(idx,indent=2)+'\n')
src=b/'read-witness.py';s=src.read_text()
anchor='    if (boot != legacy["confirmed_v219"] and boot not in current["corroborated_v220"]'
old='and boot not in latest["corroborated_v221"] and boot not in v222["corroborated_v222"]):'
assert s.count(anchor)==s.count(old)==1
t=s.replace(anchor,'    v223 = runpy.run_path(str(reader / "history_v223.py"))["inventory"](args.capture, rows)\n'+anchor).replace(old, old[:-2]+'\n            and boot not in v223["corroborated_v223"]):')
f=p/'02-read-v223-history.patch'
f.write_text(''.join(difflib.unified_diff(s.splitlines(True),t.splitlines(True),fromfile='a/read-witness.py',tofile='b/read-witness.py')))
subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(f)],cwd=r,check=True)
assert (r/'read-witness.py').read_text()==t
scope=json.loads((p/'scope.json').read_bytes());scope['patches'].append(dict(file=f.name,directory='.',sha256=sha(f)))
scope['collector_path']='/private/var/thor-console-v223/libpong-console-v205.dylib'
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
test=(w/'check.py').read_text()
key='    print("PASS later legacy boot, two independent console histories, incomplete inventory rejection")'
add=f'''    vm["freeze_files"]=rows+newerows
    vm["files"]=crows
    vm["app_diagnostics_darwin_boot"]=newer
    manifest["verified_zero_writes"]=True
    (root/"manifest.json").write_text(json.dumps(manifest))
    (root/"capture.status").write_text("0")
    reader={str(r/'read-witness.py')!r}
    check=subprocess.run([sys.executable,"-IB",reader,root,trial],capture_output=True,text=True)
    assert check.returncode==0,check.stderr
    assert json.loads(check.stdout)["boot"]==trial
    rejected=subprocess.run([sys.executable,"-IB",reader,root,str(uuid.uuid4())],capture_output=True,text=True)
    assert rejected.returncode!=0 and "absent from both verified console histories" in rejected.stderr
    print("PASS v223 staged diagnostic ownership and v202 follow-on; unrelated boot rejected")
'''
assert test.count(key)==1
exec(compile(test.replace(key,add+key),str(w/'check.py'),'exec'),{'__file__':str(w/'check.py'),'__name__':'__main__'})
