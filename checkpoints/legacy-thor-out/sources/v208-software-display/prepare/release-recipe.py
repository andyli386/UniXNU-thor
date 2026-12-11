"""Derive the release receipt from the selected inputs and their reviewed patch digests."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parent = root.parent/'v207-software-display'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
release = json.loads((root/'prepare/selection.json').read_bytes())
base = json.loads((parent/'verification.json').read_bytes())
assert base['image_sha256'] == sha(parent/base['image']) == 'b1e38ee4d4f0458c85075d1ee86c4a34e65ed3832fbc70b6a3621dca1bbe5353'
assert release['changes'] and release['linked_sources'] and release['patches']
assert all(sha(root/'prepare'/k)==v for k,v in release['patches'].items())
units = {}
for n in release.pop('changed_paths'):
    old=parent/n
    new=root/n
    assert new.is_file() and new.resolve().is_relative_to(root)
    a,b=sha(old) if old.exists() else None,sha(new)
    assert a!=b,n
    units[n]={'parent':a,'candidate':b}
for entry,unit in release['linked_sources'].items():
    assert str(Path('build-tree/.cache/xnu-work')/unit) in units
    assert entry.endswith(('.o','.cpo'))
r=json.loads((root/'runtime/final-inputs.json').read_bytes())
old_r=json.loads((parent/'runtime/final-inputs.json').read_bytes())
name='libpong-console-v205.dylib'
assert set(r['payloads'])==set(old_r['payloads'])
assert [n for n in r['payloads'] if r['payloads'][n]!=old_r['payloads'][n]]==[name]
release['unchanged_runtime']=[n for n in r['payloads'] if n!=name]
release.update(version=208,parent_sha256=base['image_sha256'],units=units)
(root/'release-source.json').write_text(json.dumps(release,indent=2)+'\n')
