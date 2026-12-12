"""Late read failures must never deliver unchecked bytes to the storage device."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryFile, TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_recovery_preflight import CheckedImage, locked_image


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.raw = TemporaryFile(buffering=0)
        self.addCleanup(self.raw.close)
        self.data = b'a' * CheckedImage.BLOCK + b'b' * 512
        self.raw.write(self.data)
        with patch('gd13my_recovery_preflight.RESCUE_SHA256', sha256(self.data).hexdigest()):
            self.reader = CheckedImage(self.raw)

    def test_boundary_and_last_block(self):
        self.reader.seek(CheckedImage.BLOCK - 512)
        self.assertEqual(self.reader.read(1024), self.data[-1024:])
        with self.assertRaises(OSError):
            self.reader.read(1)

    def test_late_mutation_no_partial_response(self):
        self.raw.seek(CheckedImage.BLOCK + 17)
        self.raw.write(b'x')
        with self.assertRaises(OSError):
            self.reader.read(len(self.data))
        self.assertEqual(self.reader.position, 0)

    def test_late_short_read(self):
        self.raw.truncate(CheckedImage.BLOCK)
        self.reader.seek(CheckedImage.BLOCK)
        with self.assertRaises(OSError):
            self.reader.read(512)

    def test_unknown_image_rejected_before_fat_parse(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            CheckedImage(self.raw)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows sharing contract')
    def test_sharing_while_locked(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'test.img'
            path.write_bytes(self.data)
            with locked_image(path):
                with self.assertRaises(PermissionError), path.open('r+b'):
                    pass
                with self.assertRaises(PermissionError):
                    path.unlink()
            with path.open('r+b'):
                pass
