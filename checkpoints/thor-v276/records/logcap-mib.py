#!/usr/bin/env python3
"""logcap-mib.py <logcap264.c>: the diagnostic endpoint's MIB is resolved once (sysctlnametomib), not by name at every line --
on v274's first session the log capture's emit was the largest place of the render server's busiest threads (1545 ms of system
time in the sampled busy seconds); a name is looked up at every sysctlbyname call.  Exact anchors; a second run refuses."""
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
assert 'diag_mib_len' not in s
old = '''	} else {
		(void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, text, used + 1);
	}
	__atomic_store_n(&busy, 0U, __ATOMIC_RELEASE);'''
new = '''	} else {
		/* v276: the name is turned into a MIB once; sysctlbyname looks the name up at every call */
		static int diag_mib[CTL_MAXNAME];
		static size_t diag_mib_len;
		if (!diag_mib_len) {
			size_t length = CTL_MAXNAME;
			if (sysctlnametomib("kern.pong_diagnostic", diag_mib, &length)) {
				return;
			}
			diag_mib_len = length;
		}
		(void)sysctl(diag_mib, (unsigned)diag_mib_len, NULL, NULL, text, used + 1);
	}
	__atomic_store_n(&busy, 0U, __ATOMIC_RELEASE);'''
assert s.count(old) == 1
p.write_text(s.replace(old, new))
print('logcap: the MIB is resolved once')
