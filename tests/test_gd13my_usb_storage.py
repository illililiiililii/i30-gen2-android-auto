import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_musb import UsbTransferError
from gd13my_usb_storage import ReadOnlyUsbStorage


class UsbStorageTests(unittest.TestCase):
    def setUp(self):
        image = self.enterContext(tempfile.TemporaryFile())
        image.write(b'A' * 512 + b'B' * 512)
        image.flush()
        self.storage = ReadOnlyUsbStorage(image)

    def submit(self, cdb, count, direction=0x80):
        self.storage.write(1, struct.pack('<4sIIBBB', b'USBC', 17, count, direction, 0, len(cdb))
                           + cdb.ljust(16, b'\0'))

    def test_read_capacity_and_block_keep_separate_status_stage(self):
        self.submit(bytes.fromhex('25000000000000000000'), 8)
        self.assertEqual(self.storage.read(0x81, 512), struct.pack('>II', 1, 512))
        self.assertEqual(self.storage.read(0x81, 512), struct.pack('<4sIIB', b'USBS', 17, 0, 0))
        self.submit(bytes.fromhex('28000000000100000100'), 512)
        self.assertEqual(self.storage.read(0x81, 512), b'B' * 512)
        self.assertEqual(self.storage.read(0x81, 512), struct.pack('<4sIIB', b'USBS', 17, 0, 0))
        self.assertEqual(list(self.storage.reads), [(1, 1)])
        self.assertEqual(
            [(item['data_sent'], item['status_sent']) for item in self.storage.report()['recent_transfers']],
            [(8, 13), (512, 13)])

    def test_refuses_out_of_range_reads_and_writes(self):
        self.submit(bytes.fromhex('28000000000200000100'), 512)
        self.assertEqual(self.storage.read(0x81, 512), b'')
        self.assertEqual(self.storage.read(0x81, 512), struct.pack('<4sIIB', b'USBS', 17, 512, 1))
        with self.assertRaises(UsbTransferError):
            self.submit(bytes.fromhex('2a000000000000000100'), 512, 0)
        self.storage.image.seek(0)
        self.assertEqual(self.storage.image.read(512), b'A' * 512)


if __name__ == '__main__':
    unittest.main()
