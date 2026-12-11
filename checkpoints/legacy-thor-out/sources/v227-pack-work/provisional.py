"""Replay into a temporary FAT image and verify the current source snapshot."""
import runpy,tempfile,json
from pathlib import Path
w=Path(__file__).resolve().parent
r=w.parent/'v227-unified'
m=runpy.run_path(str(r/'package-v227.py'))
with tempfile.TemporaryDirectory(prefix='.interim-',dir=r) as temp:
    result=m['verify'](m['build'](Path(temp)))
print(json.dumps({k:result[k] for k in ('version','image_bytes','image_sha256','kernel_uuid','source_lock_sha256','filesystem_check','chosen_selectors','changed_fat_members','hardware_validated')},indent=2))
