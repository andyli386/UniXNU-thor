from pathlib import Path
import hashlib,json,sys,subprocess,shutil,difflib
o=Path(__file__).resolve().parents[1];b=o/'v224-unified';r=o/'v225-unified';p=r/'prepare';w=o/'v225-pack-work';s=o/'v225-settings-sampler';rel=json.loads((s/'release.json').read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def apply(src,name,description,token):
    subprocess.run([sys.executable,'-IB',w/'apply-approved.py',src,name,sha(src),'.','xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o',description,'--token',token],check=True)
apply(w/'collector.patch','01-collector-directory.patch','Identify diagnostic captures from the v225 boot in both persisted console histories.','/private/var/thor-console-v225/libpong-console-v205.dylib')
subprocess.run([sys.executable,'-IB',o/'v225-history-work/check.py'],check=True,stdout=(o/'v225-history-work/check.log').open('w'))
subprocess.run([sys.executable,'-IB',w/'prepare-host.py'],check=True,stdout=(p/'evidence/mixed-boot-reader.log').open('w'))
f=Path('device/scripts/build-xnu-ipados18.sh');old=(b/f).read_text();name='libpong-settings-v185.dylib';tag='/private/var/pong/libpong-settings-v225.dylib';previous='/private/var/pong/libpong-settings-v223.dylib'
assert old.count(previous)==1
target=old.replace(previous,tag);diff=w/'settings-route.patch'
diff.write_text(''.join(difflib.unified_diff(old.splitlines(True),target.splitlines(True),fromfile='a/'+str(f),tofile='b/'+str(f))))
apply(diff,'03-settings-private-filename.patch','Record bounded main-thread program-counter samples during a Settings tap, ending when the navigation push begins.',tag)
src=Path(rel['candidate_path']);delta=Path(rel['patch'])
assert rel['parent_and_patch_replay_byteidentical'] and rel['candidate']==sha(src)=='3a851eab8aa8a03703cbac40515329e1e730af148397a8fb07691916656018ed'
assert rel['parent']==sha(b/'runtime'/name)=='9a3c7e995ac3cedaa678626210af4982d9f8fc4fbf968432362b53ea6392646a'
assert rel['patch_sha256']==sha(delta)=='157ed744c0149de97af589b176941af87f8e019ef3662003b50e7a3959c0c5e5'
d=p/'settings';d.mkdir();shutil.copy2(src,d/name);shutil.copy2(delta,d/'settings.patch');original=o/'v223-navcpu-fallback/candidate';base=d/'base';base.mkdir()
for path in original.iterdir():
    if path.is_file():shutil.copy2(path,base/path.name)
shutil.copy2(w/'replay-settings.py',d/'replay.py')
for n in ('release.json','release.log','release.status','tests.log','tests.status','integration.log','verify-real-libsystem.log'):
    shutil.copy2(s/n,p/'evidence'/('settings-'+n))
scope=json.loads((p/'scope.json').read_bytes());scope['settings']=dict(name=name,sha256=sha(src),uuid=rel['uuid'],bytes=src.stat().st_size,stage_path=tag)
scope['kernel_new_strings'].append('Pong Settings: Trace tapPC225')
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
subprocess.run([sys.executable,'-IB',p/'stage-path.py','stage'],check=True)
subprocess.run([sys.executable,'-IB',p/'stage-settings.py','stage'],check=True)
