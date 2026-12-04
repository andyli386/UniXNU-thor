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
import pong_usb_ports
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
        observed_live = []
        def write_log():
            if dtr.wait(3):
                os.write(master, data[:8])
                for _ in range(40):
                    if output.exists() and output.read_bytes() == data[:8]:
                        observed_live.append(True)
                        break
                    time.sleep(0.01)
                os.write(master, data[8:])
        writer = threading.Thread(target=write_log)
        writer.start()
        with patch.object(sys, 'argv', args), patch.object(fcntl, 'ioctl', set_dtr), patch.object(pong_usb_ports, 'thor_serial_ports', return_value=[os.ttyname(slave)]):
            runpy.run_path(str(program), run_name='__main__')
        writer.join()
        assert observed_live and output.read_bytes() == data
        empty = Path(tmp) / 'empty.log'
        args[-1] = str(empty)
        with patch.object(sys, 'argv', args), patch.object(fcntl, 'ioctl', set_dtr), patch.object(pong_usb_ports, 'thor_serial_ports', return_value=[os.ttyname(slave)]):
            try:
                runpy.run_path(str(program), run_name='__main__')
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError('zero-byte stream was accepted')
        assert not empty.exists()
        with patch.object(sys, 'argv', args), patch.object(pong_usb_ports, 'thor_serial_ports', return_value=[]):
            try:
                runpy.run_path(str(program), run_name='__main__')
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError('an explicit port without the Thor identity was accepted')
        assert not empty.exists()
        other_master, other_slave = pty.openpty()
        tail = Path(tmp) / 'disconnect.log'
        other_path = os.ttyname(other_slave)
        unplugged = threading.Event()
        dtr.clear()
        def disconnect():
            try:
                if dtr.wait(2):
                    os.write(other_master, b'last record before reboot\n')
                    for _ in range(60):
                        if tail.exists() and tail.read_bytes().endswith(b'reboot\n'):
                            unplugged.set()
                            break
                        time.sleep(0.01)
            finally:
                os.close(other_master)
        cable = threading.Thread(target=disconnect)
        cable.start()
        try:
            unplug_args = [str(program), '--board', 'thor', '--seconds', '15', '--output', str(tail)]
            with patch.object(sys, 'argv', unplug_args), patch.object(fcntl, 'ioctl', set_dtr), patch.object(pong_usb_ports, 'thor_serial_ports', return_value=[other_path]):
                started = time.monotonic()
                runpy.run_path(str(program), run_name='__main__')
                assert time.monotonic() - started < 5
            assert unplugged.is_set() and tail.read_bytes() == b'last record before reboot\n'
        finally:
            cable.join()
            os.close(other_slave)
finally:
    os.close(master)
    os.close(slave)
print('Thor Mac collector: incremental capture, empty stream, device selection and disconnect passed')
