from pathlib import Path
import hashlib,shutil,subprocess,tempfile
p=Path(__file__).resolve().parent; root=p.parent.parent; old=root.parent/'v224-unified';name='libpong-settings-v185.dylib'
assert hashlib.sha256((p/'settings.patch').read_bytes()).hexdigest()=='157ed744c0149de97af589b176941af87f8e019ef3662003b50e7a3959c0c5e5'
with tempfile.TemporaryDirectory() as tmp:
    source=Path(tmp)/'source'
    shutil.copytree(p/'base',source)
    def build():
        subprocess.run(['/bin/bash','build-settings-trace.sh'],check=True,cwd=source,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        return (source/'runtime'/name).read_bytes()
    control=build()
    assert control==(old/'runtime'/name).read_bytes()
    assert hashlib.sha256(control).hexdigest()=='9a3c7e995ac3cedaa678626210af4982d9f8fc4fbf968432362b53ea6392646a'
    subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',p/'settings.patch'],check=True,cwd=source)
    candidate=build()
    assert candidate==(p/name).read_bytes()
    assert hashlib.sha256(candidate).hexdigest()=='3a851eab8aa8a03703cbac40515329e1e730af148397a8fb07691916656018ed'
print('PASS independent signed Settings parent + patch replay')
