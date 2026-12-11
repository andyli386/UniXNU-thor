from pathlib import Path
import json,shutil,hashlib,difflib,subprocess
out=Path(__file__).resolve().parent.parent
base=out/'v221-unified';r=out/'v222-unified';p=r/'prepare'
work=out/'v222-history-work'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
parent=json.loads((base/'prepare/evidence/recovery-host-inputs.json').read_bytes())
for name,want in parent.items():
    src=base/'prepare'/name;assert sha(src)==want
    df=p/name;df.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,df)
for name in ('prepare.py','capture-history.sh','history.py','report.py','check.py','check.log'):
    dst=p/'recovery-recipe'/work.name/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(work/name,dst)
shutil.copy2(work/'history.py',p/'recovery-reader/history_v222.py')
idx={str(f.relative_to(p)):sha(f) for k in ['recovery-reader','recovery-recipe'] for f in sorted((p/k).rglob('*')) if f.is_file()}
(p/'evidence/recovery-host-inputs.json').write_text(json.dumps(idx,indent=2)+'\n')
s=json.loads((p/'scope.json').read_bytes())
source=base/'read-witness.py';target=r/source.name
text=source.read_text()
old='    if boot != legacy["confirmed_v219"] and boot not in current["corroborated_v220"] and boot not in latest["corroborated_v221"]:'
assert text.count(old)==1
new=text.replace(old,'''    v222 = runpy.run_path(str(reader / "history_v222.py"))["inventory"](args.capture, rows)
    if (boot != legacy["confirmed_v219"] and boot not in current["corroborated_v220"]
            and boot not in latest["corroborated_v221"] and boot not in v222["corroborated_v222"]):''')
patch=p/'02-read-v222-history.patch'
patch.write_text(''.join(difflib.unified_diff(text.splitlines(True),new.splitlines(True),fromfile='a/'+source.name,tofile='b/'+source.name)))
subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(patch)],cwd=r,check=True)
assert target.read_text()==new
s['patches'].append(dict(file=patch.name,directory='.',sha256=sha(patch)))
s['changes'].append('Stage the existing diagnostics under the v222 path and validate both console histories when recovering a bounded handset trace.')
(p/'scope.json').write_text(json.dumps(s,indent=2)+'\n')
test=(work/'check.py').read_text()
needle='    print("PASS later legacy boot, two independent console histories, incomplete inventory rejection")'
insert=f'''    vm["freeze_files"]=rows+newerows
    vm["files"]=crows
    vm["app_diagnostics_darwin_boot"]=newer
    manifest["verified_zero_writes"]=True
    (root/"manifest.json").write_text(json.dumps(manifest))
    (root/"capture.status").write_text("0")
    reader={str(target)!r}
    check=subprocess.run([sys.executable,"-IB",reader,root,trial],capture_output=True,text=True)
    assert check.returncode==0,check.stderr
    assert json.loads(check.stdout)["boot"]==trial
    reject=subprocess.run([sys.executable,"-IB",reader,root,str(uuid.uuid4())],capture_output=True,text=True)
    assert reject.returncode!=0 and "absent from both verified console histories" in reject.stderr
    print("PASS v222 witness selects the corroborated v222 trial even when persistent v202 followed it")
'''
assert test.count(needle)==1
exec(compile(test.replace(needle,insert+needle),str(work/'check.py'),'exec'),{'__file__':str(work/'check.py'),'__name__':'__main__'})
