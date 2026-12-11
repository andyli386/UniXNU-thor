from pathlib import Path
import copy,importlib.util,json,tempfile
root=Path(__file__).resolve().parent
fixture=root.parent/'recovery-v203-display-20261123T054437Z.OIoOnZ'
spec=importlib.util.spec_from_file_location('freeze',root/'freeze-evidence.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
original=json.loads((fixture/'manifest.json').read_text())
assert len(module.report(fixture)['files'])==38
with tempfile.TemporaryDirectory() as wd:
 d=Path(wd);(d/'Data').symlink_to(fixture/'Data')
 m=copy.deepcopy(original);data=m['volumes']['Data'];data['freeze_schema']=205
 keys={r['path'] for r in data['freeze_files']}
 for p in module.PATHS:
    if p not in keys:data['freeze_files'].append(dict(path=p,exists=False))
 (d/'manifest.json').write_text(json.dumps(m))
 assert len(module.report(d)['files'])==46
 data['freeze_files']=data['freeze_files'][:38]
 (d/'manifest.json').write_text(json.dumps(m))
 try:module.report(d)
 except ValueError:pass
 else:raise AssertionError('accepted missing app slots from v205 manifest')
print('old 38 and v205 46 inventories decoded, truncated v205 inventory rejected')
