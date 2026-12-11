from pathlib import Path
import hashlib,shutil,subprocess,tempfile
p=Path(__file__).resolve().parent; root=p.parent.parent; old=root.parent/'v224-unified';name='libpong-settings-v185.dylib'
assert hashlib.sha256((p/'settings.patch').read_bytes()).hexdigest()=='7b058b7f754cc4917535d6401d01fdf71b558e46124d384388bf697647510435'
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
    assert hashlib.sha256(candidate).hexdigest()=='c7e016950f6e2636e6cd1fcd07fdef80f5f53e153bb146731750f1114f192f18'
print('PASS independent signed Settings parent + patch replay')
