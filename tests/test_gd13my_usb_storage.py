import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_musb import DMA_BUS_ERROR, DMA_ENABLE, RX_READY, UsbTransferError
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

    def configure_dma(self, count):
        musb = self.storage.controller
        memory = bytearray(8192)
        musb.dma_memory = (
            lambda address, size: 0 <= address <= len(memory) - size,
            lambda address, size: memory[address:address + size],
            lambda address, data: memory.__setitem__(slice(address, address + len(data)), data),
        )
        musb.set_cable(True, high_speed=True)
        musb.write(0x114, 2, 512)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x208, 4, 0)
        musb.write(0x20c, 4, count)
        return musb, memory

    def test_mode_one_reads_eight_blocks_then_requests_csw_separately(self):
        data = bytes(range(256)) * 16
        self.storage.image.seek(0)
        self.storage.image.write(data)
        self.storage.image.flush()
        self.storage.blocks = 8
        musb, memory = self.configure_dma(len(data))
        self.submit(bytes.fromhex('28000000000000000800'), len(data))
        musb.write(0x204, 2, 0x1d)
        musb.write(0x116, 2, 0xc020)
        self.assertEqual(memory[:len(data)], data)
        self.assertEqual(musb.read(0x208, 4), len(data))
        self.assertEqual(musb.read(0x20c, 4), 0)
        self.assertEqual(musb.read(0x116, 2) & RX_READY, 0)
        self.assertEqual(musb.read(0x204, 2) & DMA_ENABLE, 0)
        self.assertEqual(musb.read(0x200, 1), 1)
        self.assertEqual(musb.read(4, 2), 0)
        self.assertEqual(self.storage.transfers[-1]['status_sent'], 0)
        musb.write(0x116, 2, 0x20)
        self.assertEqual(musb.read(0x118, 2), 13)
        self.assertEqual(musb.read(0x24, 4), int.from_bytes(b'USBS', 'little'))
        self.assertEqual(musb.read(0x24, 4), 17)
        self.assertEqual(musb.read(0x24, 4), 0)
        self.assertEqual(musb.read(0x24, 1), 0)
        self.assertEqual(self.storage.transfers[-1]['status_sent'], 13)

    def test_mode_one_short_tail_stays_in_fifo_with_dma_residue(self):
        musb, memory = self.configure_dma(1024)
        self.storage.incoming.extend((b'x' * 512, b'tail'))
        self.storage.transfers.append({'data_sent': 0, 'status_sent': 0})
        musb.write(0x204, 2, 0x1d)
        musb.write(0x116, 2, 0xc020)
        self.assertEqual(memory[:516], b'x' * 512 + bytes(4))
        self.assertEqual(musb.read(0x208, 4), 512)
        self.assertEqual(musb.read(0x20c, 4), 512)
        self.assertEqual(musb.read(0x116, 2) & 0x4001, RX_READY)
        self.assertEqual(musb.read(0x118, 2), 4)
        self.assertEqual(musb.read(0x200, 1), 0)
        self.assertEqual(musb.read(4, 2), 2)
        self.assertEqual(musb.read(0x24, 4), int.from_bytes(b'tail', 'little'))

    def test_mode_one_waiting_autorequest_cancels_or_detaches(self):
        for detach in (False, True):
            with self.subTest(detach=detach):
                musb, memory = self.configure_dma(1024)
                self.storage.incoming.append(b'x' * 512)
                self.storage.transfers.append({'data_sent': 0, 'status_sent': 0})
                musb.write(0x204, 2, 0x1d)
                musb.write(0x116, 2, 0xc020)
                self.assertEqual(musb.pending_reads, {1})
                if detach:
                    musb.set_cable(False)
                else:
                    musb.write(0x204, 2, 0x1c)
                self.assertFalse(musb.pending_reads)
                self.assertEqual(musb.read(0x208, 4), 512)
                self.assertEqual(musb.read(0x20c, 4), 512)
                self.assertEqual(musb.read(0x204, 2) & (DMA_BUS_ERROR | DMA_ENABLE),
                                 DMA_BUS_ERROR if detach else 0)
                self.assertEqual(musb.read(0x200, 1), int(detach))
                self.assertEqual(memory[512:1024], bytes(512))
                musb.set_cable(False)

    def test_mode_one_invalid_memory_raises_dma_bus_error(self):
        musb, memory = self.configure_dma(4096)
        musb.write(0x208, 4, len(memory) - 512)
        musb.write(0x204, 2, 0x1d)
        self.assertEqual(musb.read(0x204, 2) & (DMA_BUS_ERROR | DMA_ENABLE), DMA_BUS_ERROR)
        self.assertEqual(musb.read(0x20c, 4), 4096)
        self.assertEqual(musb.read(0x200, 1), 1)


if __name__ == '__main__':
    unittest.main()
