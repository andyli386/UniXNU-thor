from pathlib import Path
import shutil,subprocess,tempfile
w=Path(__file__).resolve().parent
o=next(d for d in w.parents if (d/'v226-unified/package-v226.py').is_file())
src=o/'v221-graphics-work/verify-plane.py'
script=src.read_text()
start=script.index("for tag,src in ")
end=script.index(":\n",start)
script=script[:start]+"""for tag,src in [('v226',p/'v226.mm'),('v227',p/'v227.mm')]"""+script[end:]
script=script.replace("'fixed' if tag=='candidate' else 'baseline'","'fixed'")
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    a=o/'v226-unified/prepare/metal'
    name=p/'NativeBridgeMetalFrontend.mm'
    shutil.copy2(a/'control-source.mm',name)
    subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(a/'bridge.patch')],cwd=p,check=True)
    shutil.copy2(name,p/'v226.mm')
    subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(w/'0001-restore-iosurface-implicit-maintenance.patch')],cwd=p,check=True)
    shutil.copy2(name,p/'v227.mm')
    hook=p/'run.py';hook.write_text(script)
    shutil.copy2(src.parent/'plane-test.mm.in',p)
    subprocess.run(['/opt/homebrew/bin/python3.13',str(hook)],check=True)
