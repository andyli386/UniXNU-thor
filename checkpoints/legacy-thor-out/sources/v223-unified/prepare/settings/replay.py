"""Rebuild the original Settings source, check archived SDK differences, then verify the selected patch and signed output."""
from pathlib import Path
import hashlib,subprocess,tempfile,shutil,sys
p=Path(__file__).resolve().parent;o=p.parents[2];b=o/'v185-settings-staging';n='libpong-settings-v185.dylib'
assert hashlib.sha256((p/'settings.patch').read_bytes()).hexdigest()=='48c40594b288ddac3a19fbe02d94b5db3e34cae344f58e972fc20b1afcfe93c5'
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    for k in ('build-settings-trace.sh','navigation_completion185.h','navigation_completion185.m','settings_trace18.c'):
        shutil.copy2(b/k,d/k)
    def build():
        cp=subprocess.run(['/bin/bash',d/'build-settings-trace.sh'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    build()
    subprocess.run([sys.executable,'-IB',p/'control-check.py',o/'v222-unified/runtime'/n,d/'runtime'/n],check=True)
    for flags in (['--check'],[]):
        subprocess.run(['git','apply',*flags,str(p/'settings.patch')],cwd=d,check=True)
    assert hashlib.sha256((p/'cpu.patch').read_bytes()).hexdigest()=='9378fb335d39da816c8751a193a8721317aa6003edc971eadafb19a067cf30bd'
    for flags in (['--check'],[]):
        subprocess.run(['git','apply',*flags,str(p/'cpu.patch')],cwd=d,check=True)
    build()
    actual=(d/'runtime'/n).read_bytes()
    assert actual==(p/n).read_bytes()
    assert hashlib.sha256(actual).hexdigest()=='9a3c7e995ac3cedaa678626210af4982d9f8fc4fbf968432362b53ea6392646a'
print('PASS independently rebuilt and signed ARM64 Settings candidate')
