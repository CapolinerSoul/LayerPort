from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import version


class VersionTests(unittest.TestCase):
    def test_public_history(self):
        version.check()
        self.assertIn(version.VERSION, version.windows_resource())

    def test_valid_sequence(self):
        version.check_history([*version.HISTORY, '0.3.4', '0.4.0-alpha.1',
                               '0.4.0-alpha.2', '0.4.0-beta.1', '0.4.0-rc.1', '0.4.0', '1.0.0'])

    def test_invalid_history(self):
        for tail in [['0.3.3'], ['0.3.5'], ['0.4.1'], ['0.4.0-beta.0'],
                     ['0.4.0-rc.1', '0.4.0-alpha.1'], ['0.4.0-alpha.1', '0.4.0-alpha.3'],
                     ['0.4.0-beta.1', '0.3.4'], ['00.4.0']]:
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                version.check_history([*version.HISTORY, *tail])
        with self.assertRaises(ValueError):
            version.check_history(['0.3.0','0.3.1','0.3.2','0.3.3'])

    def test_metadata(self):
        v = version.VERSION
        preview = '-' in v
        version.check(tag='v'+v, title='LayerPort '+v+' - Test', prerelease=preview)
        for args in [dict(tag=v), dict(title='LayerPort '+v+'1'), dict(prerelease=not preview)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                version.check(**args)

    def test_stale_file(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'docs').mkdir()
            files = ['README.md', 'docs/index.html', 'CHANGELOG.md']
            for path in files:
                (root/path).write_bytes((version.ROOT/path).read_bytes())
            for path in files:
                dest = root/path
                good = dest.read_bytes()
                dest.write_bytes(good.replace(version.VERSION.encode(), b'9.9.9', 1))
                with self.subTest(path=path), self.assertRaises(ValueError):
                    version.check(root)
                dest.write_bytes(good)
