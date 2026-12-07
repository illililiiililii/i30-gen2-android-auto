from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import replay_gd13my_ram_journal as journal


class JournalReplayTests(unittest.TestCase):
    def test_resume_keeps_compact_app_and_full_media_sectors_separate(self):
        base = journal.DISK_START_LBA
        header = bytearray(512)
        header[450] = 0x0c
        header[510:] = b'\x55\xaa'
        struct.pack_into('<II', header, 454, 1, 2)
        struct.pack_into('<II', header, 486, 3, 1)
        report = {'media': {'disk_start_lba': base}, 'internal_partitions': [
            {'index': 0, 'lba': [base + 1, base + 2], 'overlay_sectors': 1},
            {'index': 2, 'lba': [base + 3, base + 3], 'overlay_sectors': 1}],
            'overlay_lba_ranges': [[base + 2, base + 3]]}
        with TemporaryDirectory() as folder, patch.object(journal, 'validate_output_scope', side_effect=Path):
            root = Path(folder)
            disk, media, records = [root / n for n in ('app', 'media', 'journal')]
            disk.write_bytes(header + b'A' * 1024)
            media.write_bytes(header + b'M' * 1536)
            records.write_bytes(struct.pack('<I', base + 2) + b'X' * 512 +
                                struct.pack('<I', base + 3) + b'Y' * 512)
            journal.replay(disk, media, records, report, root / 'ok')
            self.assertEqual((root / 'ok/app.img').read_bytes(), header + b'A' * 512 + b'X' * 512)
            self.assertEqual((root / 'ok/internal.img').read_bytes(), header + b'M' * 1024 + b'Y' * 512)
            self.assertEqual(disk.read_bytes(), header + b'A' * 1024)
            self.assertEqual(media.read_bytes(), header + b'M' * 1536)
            with self.assertRaisesRegex(ValueError, 'APP-only'):
                journal.replay(disk, media, records, report, root / 'outside', app_only=True)
            self.assertFalse((root / 'outside').exists())
            compact_report = dict(report, overlay_lba_ranges=[[base + 2, base + 2]])
            compact_report['internal_partitions'] = [report['internal_partitions'][0],
                                                     dict(report['internal_partitions'][1], overlay_sectors=0)]
            compact = root / 'one-record'
            compact.write_bytes(records.read_bytes()[:516])
            journal.replay(disk, media, compact, compact_report, root / 'compact', app_only=True)
            self.assertEqual((root / 'compact/app.img').read_bytes(), header + b'A' * 512 + b'X' * 512)
            self.assertFalse((root / 'compact/internal.img').exists())
            journal.replay(disk, media, records, report, root / 'settings', settings_overlay=True)
            self.assertEqual((root / 'settings/app.img').read_bytes(), header + b'A' * 512 + b'X' * 512)
            self.assertEqual((root / 'settings/settings.bin').read_bytes(), records.read_bytes()[516:])
            self.assertFalse((root / 'settings/internal.img').exists())
            out_of_order = dict(report, overlay_lba_ranges=[[base + 3, base + 3], [base + 2, base + 2]])
            with self.assertRaisesRegex(ValueError, 'ordered'):
                journal.replay(disk, media, records, out_of_order, root / 'bad-order', settings_overlay=True)
            records.write_bytes(records.read_bytes()[:-1])
            with self.assertRaisesRegex(ValueError, 'Incomplete journal'):
                journal.replay(disk, media, records, report, root / 'partial')
            self.assertFalse((root / 'partial').exists())
