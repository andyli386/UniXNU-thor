#!/usr/bin/env python3
"""pagecache-kib.py <NativeAdrenoMemory.cpp>: the sizes line prints its sizes in KiB (on v274's first session every size under a
MiB printed '0 MiB').  Exact anchors; a second run refuses."""
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
assert 'KiB %u/%u/%u' not in s
old = '''			/* with %zu a kernel printf prints the count of a pointer of the build: it is printed in MiB here */
			used+=size_t(snprintf(text+used,sizeof text-used-1,"%s%llu MiB %u/%u/%u",used?", ":"",
			    (unsigned long long)(size.bytes>>20),size.takes,size.hits,size.offers));'''
new = '''			/* with %zu a kernel printf prints the count of a pointer of the build: it is printed in KiB here (in MiB every
			 * size under a MiB printed 0 MiB, as on the first session of v274) */
			used+=size_t(snprintf(text+used,sizeof text-used-1,"%s%llu KiB %u/%u/%u",used?", ":"",
			    (unsigned long long)(size.bytes>>10),size.takes,size.hits,size.offers));'''
assert s.count(old) == 1
p.write_text(s.replace(old, new))
print('page cache: the sizes in KiB')
