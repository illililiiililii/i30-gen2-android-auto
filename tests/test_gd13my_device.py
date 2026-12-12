"""Keep bench-only clock and diagnostics out of WinCE device packages."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import audit_gd13my_oem_app as oem
from build_ce_usb import build
from gd13my_release_preflight import embedded_bench_clock


class DeviceBuildTest(unittest.TestCase):
    def test_reject_bench_options_before_compilation(self):
        for flag in ('aa_diagnostics', 'local_mtls_test', 'custom_peer_validation',
                     'virtual_lcd_bench', 'field_accel_detail', 'video_fast_poll', 'video_batch_read',
                     'ui_config_experiment', 'ui_config_discovery', 'h264_profile',
                     'h264_fast_copy', 'h264_neon_chroma', 'neon_bgra'):
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, 'bench-only'):
                build(None, None, device_build=True, **{flag: True})

    def test_exact_duplicate_archive_member_rejected_before_disk_read(self):
        for second in ('/a', '/A'):
            entries = [('/a', b'original'), (second, b'replacement')]
            with patch.object(oem, 'app_files', return_value=entries), patch.object(Path, 'read_bytes', return_value=b''):
                with self.assertRaisesRegex(ValueError, 'conflicting'):
                    oem.audit(None, None, Path('.'), [])

    def test_embedded_clock_without_external_file(self):
        for marker in (b'I30UTC01', '-i30clock'.encode('utf-16le'),
                       'i30-emu-utc.bin'.encode('utf-16le')):
            files = {'/i30aa.exe': b'MZ' + marker, '/i30usb.dll': marker,
                     '/text.txt': marker, '/stock.exe': b'MZ'}
            self.assertEqual(list(embedded_bench_clock(files)), ['/i30aa.exe', '/i30usb.dll'])
