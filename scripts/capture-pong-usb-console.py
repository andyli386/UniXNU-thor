#!/usr/bin/env python3
"""Save bounded, read-only Pong CDC console output without rebooting the phone."""
import argparse
from contextlib import ExitStack
import errno
import fcntl
import os
from pathlib import Path
import select
import struct
import termios
import time
from pong_usb_ports import serial_ports, thor_serial_ports

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--board', choices=('pong', 'thor'), default='pong')
p.add_argument('--port', help='CDC serial path; Thor requires a matching USB identity')
p.add_argument('--wait', type=float, default=0, help='seconds to wait for the selected board to enumerate (up to 600)')
p.add_argument('--seconds', type=float, default=15)
p.add_argument('--max-bytes', type=int, default=1048576)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
max_seconds = 6 * 3600 if a.board == 'thor' else 60
max_bytes = (64 if a.board == 'thor' else 16) * 1048576
if not 0 < a.seconds <= max_seconds or not 1 <= a.max_bytes <= max_bytes:
    p.error(f'use 0..{max_seconds} seconds and 1..{max_bytes} bytes')
if not 0 <= a.wait <= 600:
    p.error('--wait must be between 0 and 600 seconds')
find_ports = thor_serial_ports if a.board == 'thor' else serial_ports
deadline = time.monotonic() + a.wait
while True:
    if a.port and a.board == 'pong':
        ports = [a.port] if os.path.exists(a.port) else []
    else:
        ports = [port for port in find_ports() if not a.port or port == a.port]
    if ports or time.monotonic() >= deadline:
        break
    time.sleep(min(1, max(0, deadline - time.monotonic())))
if len(ports) != 1:
    p.error(f'expected one {a.board} CDC log port; found {len(ports)}')
if a.output.exists():
    p.error('preserving existing output; choose a new path')
a.output.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(ports[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
try:
    attributes = termios.tcgetattr(fd)
    attributes[0] = attributes[1] = attributes[3] = 0
    attributes[2] = termios.CLOCAL | termios.CREAD | termios.CS8
    attributes[4] = attributes[5] = termios.B115200
    attributes[6][termios.VMIN] = attributes[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attributes)
    # Standard CDC host-open handshake; never transmit a command/payload.
    fcntl.ioctl(fd, termios.TIOCMBIS, struct.pack('I', termios.TIOCM_DTR))
    deadline = time.monotonic() + a.seconds
    first_data_deadline = min(deadline, time.monotonic() + 60) if a.board == 'thor' else deadline
    received = 0
    with ExitStack() as files:
        output = None
        while time.monotonic() < (deadline if received else first_data_deadline) and received < a.max_bytes:
            ready, _, _ = select.select([fd], [], [], min(1, max(0, deadline - time.monotonic())))
            if not ready:
                continue
            try:
                block = os.read(fd, min(16384, a.max_bytes - received))
            except BlockingIOError:
                continue
            except OSError as error:
                if error.errno in (errno.EIO, errno.ENXIO, errno.ENODEV):
                    break
                raise
            if not block:
                break
            if output is None:
                output = files.enter_context(a.output.open('xb'))
            output.write(block)
            output.flush()
            received += len(block)
        if output is None:
            if a.board == 'thor':
                p.exit(2, 'Thor CDC port opened but delivered zero bytes\n')
            a.output.touch(exist_ok=False)
finally:
    os.close(fd)
print(f'{received} live USB console bytes saved to {a.output}')
