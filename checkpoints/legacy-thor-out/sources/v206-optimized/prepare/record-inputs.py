"""Record exact changed release inputs after all selected work has been staged."""
from pathlib import Path
import hashlib, json, runpy, subprocess, sys

out=Path(__file__).resolve().parents[1];base=out.parent/'v205-software-display'
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
plan=json.loads((out/'prepare/selected.json').read_bytes())
runtime=json.loads((base/'runtime/final-inputs.json').read_bytes())
abi=runpy.run_path(str(out.parent/'v200-turnip-ab-candidate/package-v200.py'))['MACHO']
for name,row in runtime['payloads'].items():
    path=out/'runtime'/name;original=base/'runtime'/name
    if path.read_bytes()!=original.read_bytes():
        if name not in plan.get('updated_payloads',[]): raise ValueError('unapproved payload '+name)
        subprocess.run(['codesign','--verify','--strict',str(path)],check=True)
        row.update(sha256=H(path),bytes=path.stat().st_size,uuid=abi(path.read_bytes())['uuid'])
(out/'runtime/final-inputs.json').write_text(json.dumps(runtime,indent=2)+'\n')
units={}
for name in plan['units']:
    old=base/name; candidate=out/name
    osum=H(old) if old.is_file() else None; nsum=H(candidate)
    if osum==nsum: raise ValueError('unchanged input '+name)
    if 'sha256' in plan and name in plan['sha256']: assert nsum==plan['sha256'][name],name
    units[name]=dict(parent=osum,candidate=nsum)
release=dict(version=206,parent_sha256='9cf28b96a1163f1e3bd50a68285b642414861c8f30d40b273f8b62abc1d6bde4',
    units=units,changes=plan['changes'],new_kernel_markers=plan['new_kernel_markers'],trial_markers=plan['trial_markers'],
    patches={p.name:H(p) for p in sorted((out/'prepare').glob('*.patch'))})
(out/'release-source.json').write_text(json.dumps(release,indent=2)+'\n')
