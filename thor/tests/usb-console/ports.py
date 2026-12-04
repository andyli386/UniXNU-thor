"""A phone in fastboot or an unrelated CDC device must not be selected."""
from pathlib import Path
import importlib.util
src = Path(__file__).resolve().parents[3] / 'scripts/pong_usb_ports.py'
spec = importlib.util.spec_from_file_location('ports', src)
ports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ports)
def tree(serial, product, cls=2, path='/dev/cu.usbmodemTHOR1'):
    return {'bDeviceClass': 2, 'USB Serial Number': serial, 'USB Product Name': product,
            'IORegistryEntryChildren': [{'bInterfaceClass': cls, 'bInterfaceSubClass': 2},
                                        {'IOCalloutDevice': path}]}
board = tree('THOR-SM8475', 'Thor XNU console')
other = tree('PONG-SM8475', 'Pong XNU console')
assert ports.thor_serial_ports([other]) == []
assert ports.thor_serial_ports([tree('THOR-SM8475', 'Android Bootloader')]) == []
assert ports.thor_serial_ports([tree('THOR-SM8475', 'Thor XNU console', cls=255)]) == []
assert ports.thor_serial_ports([board, other, board]) == ['/dev/cu.usbmodemTHOR1']
print('Thor USB host identification: passed')
