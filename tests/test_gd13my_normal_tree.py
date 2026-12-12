from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from audit_gd13my_normal_tree import listed_paths, verify


class NormalTree(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / 'gd13my').mkdir()
        (self.root / 'gd13my' / 'APP.hdr').write_bytes(b'x')
        self.files = {'gd13my/app.hdr': {}}

    def test_report_windows_metadata(self):
        (self.root / 'System Volume Information').mkdir()
        paths, skipped = listed_paths(self.root, self.files)
        self.assertEqual(paths.keys(), self.files.keys())
        self.assertEqual(skipped, ['System Volume Information'])

    def test_reject_extra_entry(self):
        (self.root / 'gd13my' / 'Other').mkdir()
        with self.assertRaises(ValueError):
            listed_paths(self.root, self.files)

    def test_reject_missing_entry(self):
        with self.assertRaises(ValueError):
            listed_paths(self.root, {**self.files, 'install.exe': {}})

    def test_reject_untrusted_manifest(self):
        with self.assertRaisesRegex(ValueError, 'Unknown normal'):
            verify(self.root, self.root / 'gd13my' / 'APP.hdr')
