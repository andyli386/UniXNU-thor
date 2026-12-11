from pathlib import Path
import ast, difflib, runpy, subprocess, sys, tempfile
work=Path(__file__).resolve().parent
out=work.parents[1]
src=out/'v225-history-work/prepare.py'
s=src.read_text()
tag='revise("capture-reconnect.py", [\n'
patch='''    ("        freeze_files = [", """        # Settings' durable return journal has its own single fixed path and size limit.
        manifest['volumes'][region]['files'] += probe(container, volume,
            ['mobile/Library/Logs/ThorSettingsReturn-v225.bin'], 'Data',
            lambda name, ino: ino.is_reg and ino.size <= 65536)
        freeze_files = ["""),
'''
assert s.count(tag)==1
new=s.replace(tag,tag+patch)
assert new.count("ThorSettingsReturn-v225.bin")==1
(work/'v225-history-return.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),fromfile='a/v225-history-work/prepare.py',tofile='b/v225-history-work/prepare.py')))
# Stage exactly what recovery would run, in the original dependency layout.
with tempfile.TemporaryDirectory() as folder:
    base=Path(folder)
    for sub in ('v219-history-capture-work','v210-app-stall'):
        (base/sub).symlink_to(out/sub,target_is_directory=True)
    tool=base/'v225-history-work';tool.mkdir()
    (tool/'prepare.py').write_text(new);(tool/'history.py').symlink_to(src.with_name('history.py'))
    target=base/'stage';target.mkdir()
    subprocess.run([sys.executable,'-IB',str(tool/'prepare.py'),str(target)],check=True)
    mod=ast.parse((target/'capture-reconnect.py').read_text())
    addition=[node for node in ast.walk(mod) if isinstance(node,ast.AugAssign) and any(isinstance(x,ast.Constant) and x.value=='mobile/Library/Logs/ThorSettingsReturn-v225.bin' for x in ast.walk(node))]
    assert len(addition)==1
    items=[]
    def probe(container,volume,names,region,allow):
        assert names==['mobile/Library/Logs/ThorSettingsReturn-v225.bin'] and region=='Data'
        from types import SimpleNamespace
        for size,reg,ok in [(0,True,True),(65536,True,True),(65537,True,False),(1,False,False)]:
            assert allow(names[0], SimpleNamespace(size=size,is_reg=reg))==ok
        return [{'path':names[0],'exists':False}]
    manifest={'volumes':{'Data':{'files':[{'path':'control'}]}}}
    exec(compile(ast.Module(body=addition,type_ignores=[]),'<recipe>','exec'),dict(probe=probe,manifest=manifest,region='Data',container=None,volume=None))
    assert manifest['volumes']['Data']['files']==[{'path':'control'},{'path':'mobile/Library/Logs/ThorSettingsReturn-v225.bin','exists':False}]
print('PASS fixed recovery path, single lookup, regular file bound, legacy manifest retained')
