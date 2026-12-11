from pathlib import Path
import subprocess
import sys
import time

scripts, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(scripts))
from pong_usb_ports import serial_ports

duration = 95
deadline = time.monotonic() + duration
previous = None
while time.monotonic() < deadline:
    ports = serial_ports()
    if ports != previous:
        print(f'Pong USB console ports: {len(ports)}', flush=True)
        previous = ports
    if len(ports) == 1:
        subprocess.run([sys.executable, str(scripts / 'capture-pong-usb-console.py'),
                        '--port', ports[0], '--seconds', '40', '--max-bytes', '4194304',
                        '--output', str(out / 'live-v165-console.log')], check=True)
        break
    time.sleep(4)
else:
    print(f'No unambiguous live Pong USB console during the first {duration} seconds.', flush=True)
