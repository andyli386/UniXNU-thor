import hashlib
import json
import os
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve(strict=True)
source = root / '.cache/xnu-work'
timestamps = json.loads((root.parent / 'source-times-v160.json').read_text())
for name, (checksum, atime, mtime) in timestamps.items():
    path = source / name
    if hashlib.sha256(path.read_bytes()).hexdigest() == checksum:
        os.utime(path, ns=(atime, mtime))
