#!/usr/bin/env python3
import runpy
import unittest
from pathlib import Path

guard = runpy.run_path(str(Path(__file__).with_name('verify-boot-menu.py')))
verify = guard['validate_menu']


def check(args, **extra):
    base = {'id': 'boot', 'type': 'xnu', 'args': args}
    return verify({'boot': {'default': 'boot'}, 'entry': [{**base, **extra}]},
                  {'boot_args': args})


class RuntimeBootArgs(unittest.TestCase):
    def test_source_layout(self):
        guard['verify_abi']()

    def test_maximum(self):
        self.assertEqual(check('x' * 1023)[0]['argument_bytes'], 1023)

    def test_first_invalid(self):
        with self.assertRaisesRegex(ValueError, '1024 bytes'):
            check('x' * 1024)

    def test_confirmation_exact_fit(self):
        rows = check('x' * 1021, confirm='Choose', confirm_titles=['1'], confirm_args=['a'])
        self.assertEqual([row['argument_bytes'] for row in rows], [1021, 1023])

    def test_confirmation_separator(self):
        with self.assertRaisesRegex(ValueError, '1024 bytes'):
            check('x' * 1023, confirm='Choose', confirm_titles=['one'], confirm_args=[''])

    def test_later_alternative(self):
        with self.assertRaisesRegex(ValueError, '1024 bytes'):
            check('x' * 1020, confirm='Choose', confirm_titles=['one', 'two'], confirm_args=['a', 'abc'])

    def test_later_entry(self):
        with self.assertRaisesRegex(ValueError, '1024 bytes'):
            verify({'entry': [{'type': 'xnu', 'args': 'a'},
                              {'type': 'xnu', 'args': 'b' * 1024}]}, {'boot_args': 'a'})

    def test_non_ascii(self):
        with self.assertRaisesRegex(ValueError, 'ASCII'):
            check('é')

    def test_nul(self):
        with self.assertRaises(ValueError):
            check('abc\0def')

    def test_manifest_divergence(self):
        with self.assertRaisesRegex(ValueError, 'manifest'):
            verify({'entry': [{'type': 'xnu', 'args': 'x'}]}, {'boot_args': 'y'})


if __name__ == '__main__':
    unittest.main()
