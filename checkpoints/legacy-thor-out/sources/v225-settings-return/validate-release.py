from pathlib import Path
import hashlib,difflib,subprocess,shutil,json,tempfile
w=Path(__file__).resolve().parent
old=w.parent/'v223-navcpu-fallback/candidate';new=w/'candidate'
subprocess.run(['/bin/bash','build-settings-trace.sh'],cwd=new,check=True)
patch=w/'0001-sample-settings-push-and-interactive-return.patch'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
files=sorted(f.name for f in new.iterdir() if f.is_file())
patch.write_text(''.join(line for name in files for line in difflib.unified_diff((old/name).read_text().splitlines(True) if (old/name).exists() else [],(new/name).read_text().splitlines(True),'a/'+name if (old/name).exists() else '/dev/null','b/'+name)))
lib=Path('runtime/libpong-settings-v185.dylib')
with tempfile.TemporaryDirectory(dir=w) as t:
    rep=Path(t)/'source'
    shutil.copytree(old,rep)
    subprocess.run(['/bin/bash','build-settings-trace.sh'],cwd=rep,check=True)
    assert sha(rep/lib)==sha(old/lib)=='9a3c7e995ac3cedaa678626210af4982d9f8fc4fbf968432362b53ea6392646a'
    subprocess.run(['patch','--batch','-F','0','-p1','-i',str(patch)],cwd=rep,check=True)
    assert all((rep/n).read_bytes()==(new/n).read_bytes() for n in files)
    subprocess.run(['/bin/bash','build-settings-trace.sh'],cwd=rep,check=True)
    assert (rep/lib).read_bytes()==(new/lib).read_bytes()
subprocess.run(['codesign','--verify','--strict',str(new/lib)],check=True)
r={'parent':sha(old/lib),'candidate':sha(new/lib),'uuid':subprocess.check_output(['xcrun','dwarfdump','--uuid',str(new/lib)],text=True).split()[1],'candidate_path':str(new/lib),'patch':str(patch),'patch_sha256':sha(patch),'parent_and_patch_replay_byteidentical':True}
(w/'release.json').write_text(json.dumps(r,indent=2)+'\n');print(r)
