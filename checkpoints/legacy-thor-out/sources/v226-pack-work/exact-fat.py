from pathlib import Path
import json,runpy,sys,tempfile
w=Path(__file__).resolve().parent
r=w.parent/'v226-unified'
expected=json.loads(Path(sys.argv[1]).read_bytes())
p=runpy.run_path(str(r/'package-v226.py'))
with tempfile.TemporaryDirectory(prefix='.preflight-replay-',dir=r) as td:
    actual=p['verify'](p['build'](Path(td)))
for n in ('image_sha256','source_lock_sha256','kernel_uuid','image_bytes','changed_fat_members'):
    assert actual[n]==expected[n],n
print(actual['image_sha256'],actual['kernel_uuid'])
