from contextlib import ExitStack
from importlib.util import find_spec
import json
from pathlib import Path
from struct import pack, pack_into, unpack_from
from tempfile import TemporaryDirectory
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from view_gd13my import DISK_START_LBA, NAVIGATION_MENU_ACK, WindowedRun

if find_spec('pyfatfs') is not None:
    from audit_gd13my_fat16_recovery import audit_allocation
    from audit_gd13my_oem_app import fat32_inventory, verify_allocation
    from gd13my_usb_32k import staged_usb_32k
    from stage_gd13my_media import inventory, verify_copy
    from verify_gd13my_oem_media import (AppSnapshots, OemMediaRun, installer_stage_passed, read_partition_journal,
                                        read_recovery_journal, read_recovery_series, read_update_journal)
else:
    OemMediaRun = None


@unittest.skipIf(OemMediaRun is None, 'Requires the OEM bench PyFatFS dependency')
class OemMediaRunTests(unittest.TestCase):
    def test_app_snapshots_capture_completed_blocks_at_separate_boundaries(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            card = Mock(write_outcomes={'completed': 20}, overlay={10: b'a' * 512})
            capture = AppSnapshots(directory, card)
            capture.poll(1)
            capture.checkpoint('app_member_dispatch', {'ticks': 2})
            card.write_outcomes['completed'] += 1024
            capture.poll(3)
            card.overlay[10] = b'b' * 512
            capture.checkpoint('component_cleanup', {'ticks': 4})
            self.assertEqual((directory / 'partial-app.bin').read_bytes(), pack('<I', 10) + b'a' * 512)
            self.assertEqual((directory / 'before-marker-removal.bin').read_bytes(),
                             pack('<I', 10) + b'b' * 512)

    def test_panel_attachment_is_deferred_and_only_runs_once(self):
        run = OemMediaRun.__new__(OemMediaRun)
        run.attach_with_panel = True
        run.usb_attached_ticks = None
        run.usb = Mock(high_speed=True)
        run.ui_commands = []
        run.clock_ticks = lambda: 150
        run.usb.controller.set_cable.assert_not_called()
        run.send_panel_command(['usb', 'attach'])
        self.assertEqual(run.usb_attached_ticks, 150)
        run.usb.controller.set_cable.assert_called_once_with(True, high_speed=True)
        with self.assertRaises(ValueError):
            run.send_panel_command(['usb', 'attach'])

    def test_staged_media_readback_rejects_changed_bytes_and_extra_files(self):
        with TemporaryDirectory() as folder:
            usb = Path(folder)
            stock = usb / 'install.exe'
            stock.write_bytes(b'stock')
            expected = inventory(usb)
            self.assertEqual(verify_copy(usb, expected), 1)
            stock.write_bytes(b'error')
            with self.assertRaisesRegex(ValueError, 'install.exe'):
                verify_copy(usb, expected)
            stock.write_bytes(b'stock')
            (usb / 'extra.bin').write_bytes(b'extra')
            with self.assertRaisesRegex(ValueError, 'extra.bin'):
                verify_copy(usb, expected)

    def test_32k_virtual_media_has_one_read_only_partition_and_verified_payload(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            tree = root / 'USB' / 'GD13MY'
            tree.mkdir(parents=True)
            member = tree / 'APP.spd.000'
            member.write_bytes(bytes(range(251)) * 173)
            (root / 'manifest.json').write_text(json.dumps({'files': inventory(root / 'USB')}))
            start, sectors = 2048, 6 * 1024 * 1024
            mbr = bytearray(512)
            mbr[450] = 0x0c
            pack_into('<II', mbr, 454, start, sectors)
            mbr[510:] = b'\x55\xaa'
            carrier = root / 'carrier.img'
            carrier.write_bytes(mbr)
            size = SimpleNamespace(st_size=(start + sectors) * 512)
            with (carrier.open('rb') as source, patch('gd13my_usb_32k.fstat', return_value=size),
                  patch('gd13my_shell_recovery_usb.fstat', return_value=size), ExitStack() as stack):
                usb, stats = staged_usb_32k(source, root, stack)
                self.assertEqual((stats['files_verified'], stats['partition_count'], stats['cluster_bytes']),
                                 (1, 1, 32768))
                usb.seek(start * 512)
                bpb = usb.read(512)
                self.assertEqual(bpb[13], 64)
                usb.seek((start + 6) * 512)
                self.assertEqual(usb.read(512), bpb)
                fat_bytes = unpack_from('<I', bpb, 36)[0] * 512
                usb.seek((start + 32) * 512)
                self.assertEqual(usb.read(fat_bytes), usb.read(fat_bytes))
                self.assertFalse(usb.writable())
            member.write_bytes(b'X' * member.stat().st_size)
            with (carrier.open('rb') as source, patch('gd13my_usb_32k.fstat', return_value=size),
                  patch('gd13my_shell_recovery_usb.fstat', return_value=size), ExitStack() as stack):
                with self.assertRaisesRegex(ValueError, 'readback failed'):
                    staged_usb_32k(source, root, stack)

    def test_preparation_requires_both_micom_returns(self):
        trace = {'files_verified': {}, 'prepare_after_checks': {}, 'handoff_second_send': {},
                 'handoff_first_return': {'r0': '0x1'}}
        report = {'stop': 'guest_stopped', 'media': {'write_outcomes': {'started': 1, 'completed': 1}},
                  'native_installer': trace}
        self.assertFalse(installer_stage_passed('prepared', report))
        trace['handoff_second_return'] = {'r0': '0x0'}
        self.assertFalse(installer_stage_passed('prepared', report))
        trace['handoff_second_return']['r0'] = '0x1'
        self.assertTrue(installer_stage_passed('prepared', report))

    def test_completion_branch_does_not_hide_failed_marker_removal(self):
        report = {'stop': 'guest_stopped', 'media': {'write_outcomes': {'started': 10, 'completed': 10}},
                  'native_installer': {
            'apply_completion_status': {}, 'apply_common_return_one': {'r0': '0x1'},
            'marker_delete_return': {'r0': '0x0'}}}
        self.assertFalse(installer_stage_passed('applied', report))
        report['native_installer']['marker_delete_return']['r0'] = '0x1'
        self.assertFalse(installer_stage_passed('applied', report))
        report['native_installer']['app_member_dispatch'] = {}
        self.assertFalse(installer_stage_passed('applied', report))
        report['native_installer']['app_header_md5_ok'] = {}
        self.assertTrue(installer_stage_passed('applied', report))
        for line in ('[DoDiskWrite] Disk write error(4098, 1) = 0x800003ec',
                     '[DoDiskWrite] Write failed! argument nStartSecNo = 4113'):
            report['serial'] = [line]
            self.assertFalse(installer_stage_passed('applied', report))
        from gd13my_mmio import DebugUart
        uart = DebugUart(trace_limit=8)
        for byte in b'starting trace\n[DoDiskWrite] Disk write error(4098, 1) = 0x800003ec\r\n':
            uart.write(0, 1, byte)
        self.assertEqual(uart.disk_write_errors, 1)
        report['serial'] = uart.output.decode().splitlines()
        report['disk_write_errors'] = uart.disk_write_errors
        self.assertFalse(installer_stage_passed('applied', report))
        report['disk_write_errors'] = 0
        self.assertFalse(installer_stage_passed('unknown', report))
        report['media']['write_outcomes']['completed'] = 9
        self.assertFalse(installer_stage_passed('applied', report))
        report['media']['write_outcomes']['completed'] = 10
        report['stop'] = 'timeout'
        self.assertFalse(installer_stage_passed('applied', report))

    def test_mirror_inventory_identifies_disk_relative_lbas_without_repair(self):
        volume = bytearray((32 + 2 * 520 + 65525) * 512)
        pack_into('<HBHB', volume, 11, 512, 1, 32, 2)
        pack_into('<IIHHI', volume, 32, len(volume) // 512, 520, 0, 0, 2)
        volume[510:512] = bytes.fromhex('55aa')
        self.assertTrue(fat32_inventory(volume, 2048)['fats_equal'])
        volume[32 * 512 + 127 * 4] = 1
        volume[(32 + 520 + 16) * 512] = 2
        result = fat32_inventory(volume, 2048)
        self.assertFalse(result['fats_equal'])
        self.assertEqual(result['first_last_different_entries'], [127, 2048])
        self.assertEqual(result['first_copy_different_lbas'], [2080, 2096])
        self.assertEqual(volume[32 * 512 + 127 * 4], 1)
        self.assertEqual(volume[(32 + 520 + 16) * 512], 2)
        pack_into('<H', volume, 40, 0x81)
        with self.assertRaises(ValueError):
            fat32_inventory(volume, 2048)

    def test_identical_fats_are_not_sufficient_for_clean_allocation(self):
        fs = Mock()
        fs.fs.root_dir.get_cluster.return_value = 2
        fs.walk.dirs.return_value = []
        fs._get_dir_entry.return_value.get_cluster.return_value = 3
        fs.fs.get_cluster_chain.side_effect = lambda n: [n]
        fs.fs.fat = [0, 0, 0xfffffff, 0xfffffff, 0]
        self.assertEqual(verify_allocation(fs, ['/x'], 3), 2)
        fs.fs.fat[4] = 0xfffffff
        with self.assertRaisesRegex(ValueError, '1 unowned'):
            verify_allocation(fs, ['/x'], 3)
        with self.assertRaisesRegex(ValueError, 'shared'):
            verify_allocation(fs, ['/x', '/y'], 3)

    def test_settings_journal_rejects_torn_duplicate_or_outside_records(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.bin'
            data = b'S' * 512
            first = pack('<I', 100) + data
            second = pack('<I', 102) + data
            path.write_bytes(first + second)
            self.assertEqual(read_partition_journal(path, 100, 102), {100: data, 102: data})
            for invalid in (first + second[:-1], first * 2, second + first, pack('<I', 99) + data,
                            pack('<I', 103) + data):
                with self.subTest(length=len(invalid)):
                    path.write_bytes(invalid)
                    with self.assertRaises(ValueError):
                        read_partition_journal(path, 100, 102)

    def test_handoff_can_finish_when_guest_ticks_stop_advancing(self):
        run = OemMediaRun.__new__(OemMediaRun)
        run.ui_commands, run.ui_replay, run.ui_control = [], (), None
        trace = {}
        run.stop_at_installer = trace, 'handoff_second_send', 100
        run.closing = Event()
        run.clock_ticks = lambda: 51
        run.idle_blocked = True
        run.service_panel()
        self.assertFalse(run.closing.is_set())

        trace['handoff_second_send'] = {'ticks': 50}
        run.idle_blocked = False
        run.service_panel()
        self.assertFalse(run.closing.is_set())
        run.idle_blocked = True
        run.service_panel()
        self.assertTrue(run.closing.is_set())

    def test_recovery_journal_only_replays_disk_a_and_its_mbr_entry(self):
        original = bytearray(512)
        original[510:] = b'\x55\xaa'
        pack_into('<II', original, 454, 8, 20)
        pack_into('<II', original, 470, 28, 20)
        recovered = bytearray(original)
        pack_into('<II', recovered, 454, 8, 19)

        def record(lba, data):
            return pack('<I', DISK_START_LBA + lba) + data

        with TemporaryDirectory() as folder:
            path = Path(folder) / 'recovery.bin'
            path.write_bytes(record(0, recovered) + record(8, bytes(512)))
            self.assertEqual(read_recovery_journal(path, original, 48)[DISK_START_LBA], recovered)
            moved = bytearray(recovered)
            pack_into('<II', moved, 454, 7, 20)
            changed_table = bytearray(recovered)
            pack_into('<I', changed_table, 470, 27)
            for invalid in (record(8, bytes(512)), record(0, moved), record(0, changed_table),
                            record(0, recovered) + record(7, bytes(512)),
                            record(0, recovered) + record(27, bytes(512)),  # old tail, outside new DiskA
                            record(0, recovered) + record(28, bytes(512))):
                path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    read_recovery_journal(path, original, 48)

    def test_raw_fat_allocation_and_guard_intersection(self):
        root = 33 * 512
        data = root + 32 * 512
        volume = bytearray(data + 4094 * 512)
        volume[21] = 0xf8
        pack_into('<4H', volume, 512, 0xfff8, 0xffff, 3, 0xffff)
        volume[root:root + 11] = b'FIRST   BIN'
        pack_into('<HI', volume, root + 26, 2, 900)

        def check():
            return audit_allocation(volume, data, 512, 512, 16 * 512, 4032)

        result = check()
        self.assertEqual(result['owned_clusters'], 2)
        self.assertEqual(result['guard_intersections'],
                         [{'short_path': '/FIRST   BIN', 'cluster': 3, 'overlap_lbas': [4098, 4098]}])
        for tail in (0, 2, 4096, 0xfff7):
            pack_into('<H', volume, 518, tail)
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                check()
        pack_into('<H', volume, 518, 0xffff)
        pack_into('<H', volume, 520, 0xffff)
        with self.assertRaisesRegex(ValueError, 'Unowned'):
            check()
        pack_into('<H', volume, 520, 0)
        volume[root + 32:root + 43] = b'SECOND  BIN'
        pack_into('<HI', volume, root + 58, 3, 388)
        with self.assertRaisesRegex(ValueError, 'shared'):
            check()

    def test_journals_refuse_ambiguous_or_out_of_image_ownership(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'overlap.bin'
            for adjacent in (0, 27, 29):
                mbr = bytearray(512)
                mbr[510:] = bytes.fromhex('55aa')
                pack_into('<II', mbr, 454, 8, 20)
                pack_into('<II', mbr, 470, adjacent, 20)
                path.write_bytes(pack('<I', DISK_START_LBA) + mbr)
                with self.subTest(adjacent=adjacent), self.assertRaises(ValueError):
                    read_recovery_journal(path, mbr, 48)
            path.write_bytes(pack('<I', DISK_START_LBA + 27) + bytes(512))
            with self.assertRaises(ValueError):
                read_update_journal(path, [{'index': 0, 'lba': [DISK_START_LBA + 8, DISK_START_LBA + 27]},
                                           {'index': 1, 'lba': [DISK_START_LBA + 27, DISK_START_LBA + 49]}])

    def test_followup_journal_excludes_mbr_and_maps(self):
        partitions = [{'index': index, 'lba': [DISK_START_LBA + x for x in bounds]} for index, bounds in
                      enumerate(((101, 119), (120, 139), (140, 159)))]
        data = bytes(512)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'normal-update.bin'
            path.write_bytes(pack('<I', DISK_START_LBA + 105) + data + pack('<I', DISK_START_LBA + 142) + data)
            self.assertEqual(read_update_journal(path, partitions), {DISK_START_LBA + 105: data, DISK_START_LBA + 142: data})
            for lba in (100, 120, 139, 160):
                with self.subTest(lba=lba):
                    path.write_bytes(pack('<I', DISK_START_LBA + lba) + data)
                    with self.assertRaises(ValueError):
                        read_update_journal(path, partitions)

    def test_stock_relocation_is_limited_to_the_new_diska(self):
        original = bytearray(512)
        original[510:] = b'\x55\xaa'
        original[450] = 0x0c
        pack_into('<II', original, 454, 2048, 524288)
        pack_into('<II', original, 470, 526336, 20)
        relocated = bytearray(original)
        relocated[450] = 6
        pack_into('<II', relocated, 454, 1, 524287)
        boot = pack('<I', DISK_START_LBA + 1) + bytes(512)
        mbr = pack('<I', DISK_START_LBA)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'stock-relocation.bin'
            path.write_bytes(mbr + relocated + boot)
            self.assertEqual(len(read_recovery_journal(path, original, 526356)), 2)
            path.write_bytes(mbr + relocated + boot + pack('<I', DISK_START_LBA + 524288) + bytes(512))
            with self.assertRaisesRegex(ValueError, 'outside DiskA'):
                read_recovery_journal(path, original, 526356)
            pack_into('<I', original, 470, 2000)
            pack_into('<I', relocated, 470, 2000)
            path.write_bytes(mbr + relocated + boot)
            with self.assertRaisesRegex(ValueError, 'overlaps'):
                read_recovery_journal(path, original, 526356)

    def test_recovery_series_checks_the_latest_partition_boundary(self):
        def table(length):
            mbr = bytearray(512)
            mbr[510:] = b'\x55\xaa'
            pack_into('<II', mbr, 454, 8, length)
            pack_into('<II', mbr, 470, 30, 20)
            return mbr

        with TemporaryDirectory() as folder:
            first, second = [Path(folder) / name for name in ('first.bin', 'second.bin')]
            mbr_lba = pack('<I', DISK_START_LBA)
            data_lba = pack('<I', DISK_START_LBA + 8)
            first.write_bytes(mbr_lba + table(19) + data_lba + b'a' * 512)
            second.write_bytes(mbr_lba + table(18) + data_lba + b'b' * 512)
            sectors, final = read_recovery_series([first, second], table(20), 50)
            self.assertEqual(final, table(18))
            self.assertEqual(sectors[DISK_START_LBA + 8], b'b' * 512)
            with self.assertRaisesRegex(ValueError, 'outside the original partition'):
                read_recovery_series([second, first], table(20), 50)

    def test_menu_event_without_menu_pixels_does_not_finish(self):
        run = OemMediaRun.__new__(OemMediaRun)
        run.stock_menu = {'consent_tap': 30, 'menu': 40}
        run.uart = Mock(output=NAVIGATION_MENU_ACK + b'\nCShotMngr::CreateShot(24)')
        run.display = Mock()
        run.display.scanout_matches.side_effect = [False, True]
        run.clock_ticks = lambda: 50
        run.closing = Event()
        with patch.object(WindowedRun, 'publish_frame'):
            run.publish_frame()
            self.assertEqual(run.stock_menu['menu_event'], 50)
            self.assertFalse(run.closing.is_set())
            run.publish_frame()
            self.assertEqual(run.stock_menu['menu_rendered'], 50)
            self.assertTrue(run.closing.is_set())
