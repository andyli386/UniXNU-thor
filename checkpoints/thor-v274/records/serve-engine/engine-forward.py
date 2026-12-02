#!/usr/bin/env python3
"""engine-forward.py <tftp-engine.inc>: the forward declaration of tftpFlush before its first use (tftpRequest), not after it."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
decl = ('''/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* The transfer is over: its port is let go before the modem (DEL_CLIENT), and its place is free. */''')
tail = '''/* The transfer is over: its port is let go before the modem (DEL_CLIENT), and its place is free. */'''
assert s.count(decl) == 1, s.count(decl)
s = s.replace(decl, tail)
old = '''/* A read or a write request on the service's port. */
static void tftpRequest('''
assert s.count(old) == 1, s.count(old)
s = s.replace(old, '''/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* A read or a write request on the service's port. */
static void tftpRequest(''')
p.write_text(s)
print('forward declaration moved')
