"""Recovery directory offsets and dry-run state counts for the Thor OS patch writer."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import os_patch as patch


class RecoveryTests(unittest.TestCase):
    def test_real_layout_and_overlap(self):
        directory = bytearray(4096)
        total = 19400773632
        struct.pack_into('<8sIIQ', directory, 0, b'SHNGROOT', 1, 3, total)
        windows = [(b'OS', 1048576, 6845104128), (b'SystemOS', 6846152704, 3963617280),
                   (b'Data', 10809769984, 8591003648)]
        for i, (name, offset, size) in enumerate(windows):
            struct.pack_into('<32sQQII', directory, 24 + i * 128, name, offset, size, 512, 1)
        self.assertEqual(patch.os_window(directory, total), windows[0][1:])
        struct.pack_into('<Q', directory, 24 + 128 + 32, 1048576)
        with self.assertRaises(AssertionError):
            patch.os_window(directory, total)

    def test_dry_run_counts_without_writes(self):
        size = patch.BLOCK
        before = bytes(16 * size)
        after = bytes([3]) * size + before[size:]
        digest = lambda data: hashlib.sha256(data).digest()
        header = struct.pack('<8sIIIIQQ', patch.MAGIC, size, 128, 303, 1, len(before), 1)
        header = (header + digest(before) + digest(after)).ljust(size, b'\0')
        record = (struct.pack('<QII', 0, patch.KIND_COMMIT, 0) +
                  digest(before[:size]) + digest(after[:size])).ljust(size, b'\0')
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / 'delta.bin'
            bundle.write_bytes(header + record + after[:size])
            image = Path(directory) / 'window.img'
            for already, contents in enumerate((before, after)):
                image.write_bytes(contents)
                target = patch.ImageTarget(image)
                result = patch.apply(bundle, target, dry_run=True, say=lambda _: None)
                self.assertEqual(result, dict(written=0, records=1, already=already))
                self.assertEqual(image.read_bytes(), contents)


if __name__ == '__main__':
    unittest.main()
