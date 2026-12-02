#!/usr/bin/env python3
"""sampler-mib.py <sample263.c>: the same for the thread sampler's lines.  Exact anchors; a second run refuses."""
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
assert 'sample_diag_mib_len' not in s
old = '''	if (__atomic_fetch_add(&lines, 1, __ATOMIC_RELAXED) >= SAMPLE_LINES) {
		return false;
	}
	(void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, (void *)text, length + 1);
	return true;'''
new = '''	if (__atomic_fetch_add(&lines, 1, __ATOMIC_RELAXED) >= SAMPLE_LINES) {
		return false;
	}
	/* v276: the name is turned into a MIB once; sysctlbyname looks the name up at every call */
	static int sample_diag_mib[CTL_MAXNAME];
	static size_t sample_diag_mib_len;
	if (!sample_diag_mib_len) {
		size_t size = CTL_MAXNAME;
		if (sysctlnametomib("kern.pong_diagnostic", sample_diag_mib, &size)) {
			return false;
		}
		sample_diag_mib_len = size;
	}
	(void)sysctl(sample_diag_mib, (unsigned)sample_diag_mib_len, NULL, NULL, (void *)text, length + 1);
	return true;'''
assert s.count(old) == 1
p.write_text(s.replace(old, new))
print('sampler: the MIB is resolved once')
