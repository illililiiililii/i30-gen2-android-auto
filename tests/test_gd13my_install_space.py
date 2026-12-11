from struct import pack, pack_into
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from gd13my_field_accel_log import summarize
from gd13my_guest_memory import sample_free_pages, sample_root_store
from gd13my_install_space import FatUsage, member_allocation


class InstallationSpace(unittest.TestCase):
    def test_allocation_rounds_each_member_individually(self):
        self.assertEqual(member_allocation((0, 1, 511, 513), 512), 2048)
        self.assertGreater(member_allocation((1, 1), 4096), member_allocation((2,), 4096))

    def test_peak_retains_old_and_new_allocations_and_ignores_fat_padding(self):
        boot = bytearray(512)
        pack_into('<HBHB', boot, 11, 512, 1, 32, 2)
        pack_into('<II', boot, 32, 32 + 2 * 512 + 65525, 512)
        boot[-2:] = b'\x55\xaa'
        data = {}

        def read(sector):
            return bytes(boot) if sector == 1 else data.get(sector, bytes(512))

        for sector in (33, 545):
            first = bytearray(512)
            pack_into('<IIII', first, 0, 0x0ffffff8, 0xffffffff, 0x0fffffff, 0xf0000000)
            data[sector] = bytes(first)
        tracker = FatUsage(read, 1, 32 + 2 * 512 + 65525)
        self.assertEqual(tracker.report()['initial_used_bytes'], [512, 512])
        new = bytearray(data[33])
        pack_into('<I', new, 12, 0x0fffffff)
        tracker.update(33, new)
        pack_into('<I', new, 8, 0)
        tracker.update(33, new)
        self.assertEqual(tracker.report()['peak_used_bytes'], [1024, 512])
        self.assertEqual(tracker.report()['final_used_bytes'], [512, 512])

    def test_malformed_or_smaller_partition_is_refused(self):
        boot = bytearray(512)
        pack_into('<HBHB', boot, 11, 512, 1, 32, 2)
        pack_into('<II', boot, 32, 32 + 2 * 512 + 65525, 512)
        boot[-2:] = b'\x55\xaa'
        with self.assertRaisesRegex(ValueError, 'FAT32 layout'):
            FatUsage(lambda _: boot, 1, 65000)

    def test_guest_sampling_skips_unmapped_boot_page(self):
        run = Mock()
        with patch('gd13my_guest_memory.translate', return_value=SimpleNamespace(physical=None)):
            self.assertEqual(sample_free_pages(run), {})
            self.assertEqual(sample_root_store(run), {})
        run.contains_ram.assert_not_called()
        run.cpu.mem_read.assert_not_called()

    def test_root_store_excludes_the_win_ce_reserve(self):
        run = Mock()
        run.cpu.mem_read.return_value = pack('<2I', 626472, 1028096)
        with patch('gd13my_guest_memory.translate', return_value=SimpleNamespace(physical=4096)):
            self.assertEqual(sample_root_store(run), {'root_store_total_bytes': 1003520,
                                                      'root_store_free_bytes': 601896,
                                                      'root_store_used_bytes': 401624})


class FieldAcceleration(unittest.TestCase):
    def test_legacy_log_has_no_hardware_counts(self):
        evidence = summarize(b"""0 video_mode 83 0
5000 perf_ms_frames 5000 100
5000 decode_calls_ms 150 800
5000 display_dropped_suppressed 2 3
5000 system_busy_ms_ram_free 1000 45000000
5000 ram_total_va_free 200000000 100000000
5000 projection_cleanup 100 1
""")
        self.assertEqual(evidence['rendered_fps'], 20.0)
        self.assertEqual(evidence['system_cpu_busy_percent'], 20.0)
        self.assertEqual(evidence['requested_modes'], ['GDI/software'])
        self.assertEqual(evidence['accelerated_counts_and_local_delay'], 'UNKNOWN')

    def test_extended_detail_ignores_incomplete_windows(self):
        evidence = summarize(b"""0 video_mode 88 0
1000 dsp_fallback 6 1
5000 perf_ms_frames 5000 70
5000 decode_calls_ms 90 800
5000 display_dropped_suppressed 1 2
5000 system_busy_ms_ram_free 4294967295 45000000
5000 ram_total_va_free 200000000 100000000
5000 vid_init_try_ok 1 1
5000 vid_decode_try_ok 61 60
5000 vid_fail_sw_pictures 1 10
5000 vid_return_ok_unknown 0 1
5000 ddraw_submit_ok 55 54
5000 ddraw_unavailable 1 0
5000 presentation_samples_ms 70 210
5000 presentation_max_ms 7 0
10000 perf_ms_frames 5000 90
10000 decode_calls_ms 90 800
""")
        self.assertEqual(evidence['rendered_fps'], 14.0)
        self.assertEqual(evidence['fallback_events'], {'decode failed': 1})
        self.assertEqual(evidence['system_cpu_busy_percent'], 'UNKNOWN')
        accel = evidence['accelerated_counts_and_local_delay']
        self.assertEqual(accel['vid_decode_try_ok'], [61, 60])
        self.assertEqual(accel['local_present_mean_ms'], 3.0)
        self.assertEqual(accel['local_present_max_ms'], 7)
