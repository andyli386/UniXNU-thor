"""Test byte-for-byte delivery through a local PTY. A PTY has no physical DTR pin."""
import fcntl
import os
from pathlib import Path
import pty
import runpy
import sys
import tempfile
import termios
import threading
import time
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[3] / 'scripts'
sys.path.insert(0, str(scripts))
program = scripts / 'capture-pong-usb-console.py'
dtr = threading.Event()
def set_dtr(fd, operation, argument):
    assert operation == termios.TIOCMBIS and os.isatty(fd)
    dtr.set()
    return 0

data = b'[2.0]: THOR test record\n[2.1]: THOR next record\n'
master, slave = pty.openpty()
try:
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / 'kernel.log'
        args = [str(program), '--board', 'thor', '--port', os.ttyname(slave),
                '--wait', '1', '--seconds', '1', '--max-bytes', str(len(data)), '--output', str(output)]
        def write_log():
            if dtr.wait(3):
                os.write(master, data[:8])
                time.sleep(0.03)
                os.write(master, data[8:])
        writer = threading.Thread(target=write_log)
        writer.start()
        with patch.object(sys, 'argv', args), patch.object(fcntl, 'ioctl', set_dtr):
            runpy.run_path(str(program), run_name='__main__')
        writer.join()
        assert output.read_bytes() == data
        empty = Path(tmp) / 'empty.log'
        args[-1] = str(empty)
        with patch.object(sys, 'argv', args), patch.object(fcntl, 'ioctl', set_dtr):
            try:
                runpy.run_path(str(program), run_name='__main__')
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError('zero-byte stream was accepted')
        assert not empty.exists()
finally:
    os.close(master)
    os.close(slave)
print('Thor Mac collector: fragmented and empty streams passed')
