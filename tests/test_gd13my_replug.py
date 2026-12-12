import sys
from hashlib import sha256
import json
from pathlib import Path
from queue import SimpleQueue
from struct import pack_into
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from verify_gd13my_virtual_phone import (
    AV_PATH, DISK_START_LBA, DISPLAY_RELEASED, GUEST_TICKS_PER_SECOND,
    LISTENER_STOPPED, MANUAL_DESTROYED, NAVIGATION_MENU_ACK, NAVIGATION_MENU_PACKET,
    NativeIntegrationRun, NativeMenuVideoRun, bench_settings, clear_virtual_phone_inputs, load_ce_candidate,
    read_field_log, sample_uyvy_overlay, verify_display_publishers,
)


def touch(action, x, y, stamp):
    return dict(action=action, x=x, y=y, timestamp_us=stamp)


class PhoneStagingTests(unittest.TestCase):
    def test_clear_prior_der_and_pem_only_in_staging_directory(self):
        with TemporaryDirectory() as tmp:
            volume = Path(tmp) / 'stage.img'
            volume.touch()
            formatter = PyFat()
            formatter.mkfs(str(volume), PyFat.FAT_TYPE_FAT12, size=1440 * 1024)
            formatter.close()
            with PyFatFS(str(volume), preserve_case=True) as fs:
                fs.makedir('/NAVI')
                for suffix in ('ca.der', 'ca.pem', 'client.der', 'client.pem',
                               'client-key.der', 'client-key.pem', 'peer-sha256.txt'):
                    fs.writebytes('/NAVI/i30-aare-' + suffix, b'old')
                fs.writebytes('/NAVI/i30-aare.opt', b'1')
                fs.writebytes('/NAVI/i30usb.dll', b'unchanged')
                fs.writebytes('/i30-aare-ca.der', b'outside')
                clear_virtual_phone_inputs(fs, '/NAVI/')
                clear_virtual_phone_inputs(fs, '/NAVI/')
                self.assertEqual(fs.listdir('/NAVI'), ['i30usb.dll'])
                self.assertEqual(fs.readbytes('/NAVI/i30usb.dll'), b'unchanged')
                self.assertEqual(fs.readbytes('/i30-aare-ca.der'), b'outside')


class ReplugTests(unittest.TestCase):
    def setUp(self):
        self.run = NativeIntegrationRun.__new__(NativeIntegrationRun)
        self.run.uart = SimpleNamespace(output=b'')
        self.run.clock_ticks = Mock(return_value=90 * GUEST_TICKS_PER_SECOND)
        self.run.soak_seconds = 0
        self.run.soak_started = None
        self.run.pending_contact = None
        self.run.camera = False
        self.run.min_free_bytes = 0

    def test_stock_usb_port_close_can_confirm_detach_without_the_poll_message(self):
        controller = SimpleNamespace(connected=False)
        self.run.phone_port = SimpleNamespace(controller=controller)
        self.run.detached_at = 0
        self.run.uart.output = DISPLAY_RELEASED + b'\nEXT_USB_PortChange(No MassStroage)\n'
        self.assertFalse(self.run.detach_finished())
        self.run.uart.output += b'SetWaitingStatus g_bAttach\n'
        self.assertTrue(self.run.detach_finished())
        controller.connected = True
        self.assertFalse(self.run.detach_finished())

    def test_accepts_only_matching_candidate_hashes_and_rom_imports(self):
        names = ('i30aa.exe', 'i30nav.dll', 'i30usb.dll')
        imports = [{'ordinal': 1, 'name': 'Example'}]
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            data = {name: name.encode('ascii') for name in names}
            for name, content in data.items():
                (folder / name).write_bytes(content)
            manifest = {name: {'sha256': sha256(content).hexdigest(), 'imports': imports}
                        for name, content in data.items()}
            (folder / 'abi.json').write_text(json.dumps(manifest), encoding='utf-8')
            with (patch('verify_gd13my_virtual_phone.rom_exports'),
                  patch('verify_gd13my_virtual_phone.inspect_ce_pe', return_value={'imports': imports}) as inspect):
                self.assertEqual(load_ce_candidate(folder), data)
                inspect.return_value = {'imports': []}
                with self.assertRaisesRegex(ValueError, 'ROM import verification'):
                    load_ce_candidate(folder)
                inspect.reset_mock()
                (folder / names[0]).write_bytes(b'wrong')
                with self.assertRaisesRegex(ValueError, 'failed hash'):
                    load_ce_candidate(folder)
                inspect.assert_not_called()

    def test_bench_settings_seed_only_changed_sectors_without_writing_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            volume, disk = root / 'settings.fat', root / 'original.img'
            start, size = 16, 2 * 1024 * 1024
            volume.touch()
            formatter = PyFat()
            formatter.mkfs(str(volume), PyFat.FAT_TYPE_FAT12, size=size)
            formatter.close()
            existing = b'100 usb_accessory_end 1 5\n'
            with PyFatFS(str(volume), preserve_case=True) as fs:
                fs.writebytes('/i30-aa-usb-audio.opt', b'')
                fs.writebytes('/i30-aa-diagnostics.log', existing)
            mbr = bytearray(512)
            mbr[510:] = b'\x55\xaa'
            pack_into('<II', mbr, 454 + 2 * 16, start, size // 512)
            original = mbr + bytes((start - 1) * 512) + volume.read_bytes() + b'extra partition'
            disk.write_bytes(original)

            self.assertEqual(bench_settings(disk, root, None, False), {})
            self.assertEqual(bench_settings(disk, root, 'aa-usb', False), {})
            overlay = bench_settings(disk, root, 'stock-bt', True, neon_bgra=True)
            self.assertTrue(overlay)
            self.assertLess(len(overlay), 16)
            self.assertTrue(all(DISK_START_LBA + start <= lba < DISK_START_LBA + start + size // 512
                                and len(sector) == 512 for lba, sector in overlay.items()))
            self.assertEqual((root / 'settings-seed.img').stat().st_size, size)
            with disk.open('rb') as source:
                self.assertEqual(read_field_log(source, SimpleNamespace(overlay=overlay), root), existing)
            with PyFatFS(str(root / 'settings-partition.img'), read_only=True) as fs:
                self.assertFalse(fs.isfile('/i30-aa-usb-audio.opt'))
                self.assertTrue(fs.isfile('/i30-aa-diagnostics.opt'))
                self.assertTrue(fs.isfile('/i30-aa-neon-bgra.opt'))
            self.assertEqual(disk.read_bytes(), original)

    def test_native_navigation_requires_matching_display_publisher_files(self):
        data = {AV_PATH + name: name.encode('ascii') for name in ('LibSystem.dll', 'LibVideo.dll')}
        files = SimpleNamespace(isfile=data.__contains__, readbytes=data.__getitem__)
        expected = {Path(path).name: sha256(content).hexdigest() for path, content in data.items()}
        verify_display_publishers(files, {'stock_display_sha256': expected})
        with self.assertRaisesRegex(ValueError, 'both stock display publishers'):
            verify_display_publishers(files, {'stock_display_sha256': {'LibSystem.dll': expected['LibSystem.dll']}})
        data[AV_PATH + 'LibVideo.dll'] = b'different'
        with self.assertRaisesRegex(ValueError, 'mismatch: LibVideo'):
            verify_display_publishers(files, {'stock_display_sha256': expected})

    def test_ddraw_sample_uses_the_padded_uyvy_plane(self):
        base, stride = 0x81000000, 1632
        size = 479 << 16 | 799
        registers = {0x14c: base, 0x158: size, 0x15c: 0x217, 0x168: 33, 0x16c: 1, 0x174: size}
        display = SimpleNamespace(reg=lambda offset: registers.get(offset, 0))
        read = Mock(return_value=bytes((90, 81, 240, 81)))
        result = sample_uyvy_overlay(display, read, lambda address, span: address == base and span < 800_000)
        self.assertEqual(result['stride'], stride)
        self.assertEqual(result['rgb'], [[255, 0, 0]] * 3)
        read.assert_any_call(base + 240 * stride + 400 * 2, 4)
        self.assertIsNone(sample_uyvy_overlay(display, read, lambda *_: False))

    def test_touch_order_detects_a_split_drag(self):
        stream = [
            touch(0, 400, 240, 0), touch(1, 400, 240, 100_000),
            touch(0, 701, 430, 200_000), touch(1, 701, 430, 1_007_000),
            touch(0, 75, 75, 1_050_000), touch(2, 250, 170, 1_150_000),
            touch(2, 550, 350, 1_250_000), touch(1, 735, 430, 1_450_000),
            touch(0, 5, 5, 1_550_000), touch(1, 5, 5, 1_650_000),
            touch(0, 794, 474, 1_750_000), touch(1, 794, 474, 1_850_000),
        ]
        self.assertTrue(self.run.touches_valid(stream, True))
        self.assertTrue(self.run.touches_valid(stream[:2], False))
        stream[6:6] = [touch(1, 250, 170, 1_160_000), touch(0, 250, 170, 1_230_000)]
        self.assertFalse(self.run.touches_valid(stream, True))

    def test_frame_burst_does_not_use_hold_budget(self):
        run = self.run
        run.stage, run.completed, run.gesture_index, run.gesture_start = 'touch', [], 1, 0
        run.green = [(0, 255, 0)]
        run.projection_pixels = Mock(return_value=run.green)
        run.contact = Mock()
        run.phone_port = SimpleNamespace(acks=11, frames=12, feedback_frame=3, touches=[
            touch(0, 400, 240, 0), touch(1, 400, 240, 100_000),
        ])
        run.inspect_projection()
        self.assertEqual(run.stage, 'touch')
        run.contact.assert_not_called()
        run.phone_port.acks = 12
        run.inspect_projection()
        self.assertEqual(run.gesture_start, run.clock_ticks())
        run.contact.assert_called_once_with(run.gestures[1])

    def test_detach_waits_for_stock_usb_teardown_after_current_disconnect(self):
        marker = b'USB Driver STATUS Detach!!!'
        self.run.phone_port = SimpleNamespace(controller=SimpleNamespace(connected=False))
        self.run.detached_at = len(marker)
        self.run.uart.output = marker + DISPLAY_RELEASED
        self.assertFalse(self.run.detach_finished())
        self.run.uart.output += marker
        self.assertTrue(self.run.detach_finished())

    def test_manual_detach_requires_fresh_teardown_before_relaunch(self):
        run = self.run
        run.expect_manual_return = True
        run.stage, run.restore_at, run.completed, run.cycles = 'detached', None, [{}], 2
        run.phone_port = SimpleNamespace(controller=SimpleNamespace(connected=False))
        run.log_milestone, run.sample_map_activity, run.micom = Mock(), Mock(), Mock()
        run.replace_phone, run.tap = Mock(), Mock()
        run.uart.output = MANUAL_DESTROYED + LISTENER_STOPPED
        run.detached_at = len(run.uart.output)
        run.uart.output += DISPLAY_RELEASED + b'USB Driver STATUS Detach!!!'
        run.inspect_projection()
        run.uart.output += LISTENER_STOPPED
        run.inspect_projection()
        run.micom.reply.assert_not_called()
        run.uart.output += MANUAL_DESTROYED
        run.inspect_projection()
        run.micom.reply.assert_called_once_with(NAVIGATION_MENU_PACKET)
        self.assertTrue(run.completed[-1]['manual_session_destroyed'])
        run.tap.assert_not_called()
        run.uart.output += NAVIGATION_MENU_ACK
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-cycle-launch')
        run.restore_at = 0
        run.inspect_projection()
        self.assertEqual(run.stage, 'frame')
        self.assertIsNone(run.restore_at)
        run.replace_phone.assert_called_once_with(attach=False)
        run.tap.assert_called_once_with(*run.native_menu_touch)

    def test_manual_return_final_cycle_waits_for_new_menu_ack(self):
        run = self.run
        run.expect_manual_return = run.reopen = True
        run.stage, run.restore_at, run.completed, run.cycles = 'detached', None, [{}], 1
        run.phone_port = SimpleNamespace(controller=SimpleNamespace(connected=False))
        run.log_milestone, run.sample_map_activity, run.micom = Mock(), Mock(), Mock()
        run.replace_phone, run.tap, run.capture_evidence = Mock(), Mock(), Mock()
        run.detached_at = 0
        run.uart.output = (DISPLAY_RELEASED + b'USB Driver STATUS Detach!!!' +
                           LISTENER_STOPPED + MANUAL_DESTROYED + NAVIGATION_MENU_ACK)
        run.inspect_projection()
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-menu')
        run.tap.assert_not_called()
        run.uart.output += NAVIGATION_MENU_ACK
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-reopen-menu')
        self.assertTrue(run.map_returned and run.manual_closed)
        run.restore_at = 0
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-reopen-frame')
        run.replace_phone.assert_called_once_with(attach=False)
        run.tap.assert_called_once_with(*run.native_menu_touch)

    def test_manual_reopen_arms_the_new_peer_before_guest_usb_request(self):
        run = self.run
        run.stage, run.restore_at, run.phone_port = 'map-reopen-menu', 0, None
        run.replace_phone, run.tap = Mock(), Mock()
        run.inspect_projection()
        run.replace_phone.assert_called_once_with(attach=False)
        run.tap.assert_called_once_with(399, 439)
        self.assertEqual(run.stage, 'map-reopen-frame')

    def test_reopened_first_frame_is_reported_once(self):
        run = self.run
        run.stage = 'map-reopen-frame'
        run.phone_port = SimpleNamespace(tls=SimpleNamespace(ready=True), acks=1, controller=Mock())
        run.projection_pixels = Mock(return_value=[(255, 0, 0)])
        run.log_milestone, run.capture_evidence, run.closing = Mock(), Mock(), Event()
        run.inspect_projection()
        run.inspect_projection()
        self.assertTrue(run.manual_reopened and run.closing.is_set())
        run.log_milestone.assert_called_once_with('manual-reopen-frame', acks=1)
        run.phone_port.controller.set_cable.assert_called_once_with(False)

    def test_manual_reopen_requires_fresh_final_cleanup_before_snapshot(self):
        run = self.run
        run.stage, run.expect_manual_return = 'map-reopen-frame', True
        run.phone_port = SimpleNamespace(tls=SimpleNamespace(ready=True), acks=1, controller=Mock())
        run.phone_port.controller.connected = False
        run.projection_pixels = Mock(return_value=[(255, 0, 0)])
        run.log_milestone, run.capture_evidence, run.closing = Mock(), Mock(), Event()
        run.uart.output = DISPLAY_RELEASED + LISTENER_STOPPED + MANUAL_DESTROYED + b'USB Driver STATUS Detach!!!'
        run.inspect_projection()
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-final-detach')
        self.assertFalse(run.closing.is_set())
        run.uart.output += DISPLAY_RELEASED + LISTENER_STOPPED + b'USB Driver STATUS Detach!!!'
        run.inspect_projection()
        self.assertFalse(run.closing.is_set())
        run.uart.output += MANUAL_DESTROYED
        run.inspect_projection()
        self.assertEqual(run.stage, 'map-reopened')
        self.assertTrue(run.closing.is_set())
        run.phone_port.controller.set_cable.assert_called_once_with(False)

    def test_closed_scanout_does_not_block_serial_progress(self):
        run = self.run
        run.stage, run.next_frame_time = 'map-close', 0
        run.closing, run.inspect_projection = Mock(), Mock()
        run.closing.is_set.return_value = False
        with patch.object(NativeMenuVideoRun, 'service_usb_test'):
            run.service_usb_test()
        run.inspect_projection.assert_called_once_with()

    def test_disk_reserve_stops_guest_before_more_serial_work(self):
        run = self.run
        run.min_free_bytes, run.next_disk_check = 8 * 2**30, 0
        run.output = Path('bench/virtual-phone')
        run.closing, run.log_milestone = Event(), Mock()
        with (patch('verify_gd13my_virtual_phone.shutil.disk_usage',
                    return_value=SimpleNamespace(free=run.min_free_bytes - 1)),
              patch.object(NativeMenuVideoRun, 'service_usb_test') as service):
            run.service_usb_test()
        service.assert_not_called()
        self.assertTrue(run.disk_reserve_reached and run.closing.is_set())
        run.log_milestone.assert_called_once_with('disk-reserve-reached', free_bytes=run.min_free_bytes - 1)

    def test_unavailable_guest_time_finishes_normal_streaming_trial_early(self):
        self.run.stage = 'frame'
        self.run.phone_port = SimpleNamespace(version=True, tls=SimpleNamespace(ready=False))
        self.run.uart.output = b'i30 CE TLS guest UTC unavailable or invalid.\r\n'
        self.run.closing, self.run.log_milestone = Mock(), Mock()
        self.run.publish_frame()
        self.assertEqual(self.run.startup_error, 'guest-utc-unavailable')
        self.run.closing.set.assert_called_once_with()
        self.run.log_milestone.assert_called_once_with('projection-startup-failed', reason='guest-utc-unavailable')

    def test_scripted_contact_waits_for_outstanding_frame(self):
        run = self.run
        run.pointer = SimpleQueue()
        run.phone_port = SimpleNamespace(focus=1, in_flight=object(), next_tick=0)
        run.contact(((400, 240, 2),))
        self.assertTrue(run.pointer.empty())
        self.assertTrue(run.phone_port.video_paused)
        run.phone_port.in_flight = None
        run.queue_contact()
        self.assertEqual([run.pointer.get_nowait() for _ in range(3)],
                         [(400, 240, True), (400, 240, True), (400, 240, False)])
        with patch.object(NativeMenuVideoRun, 'submit_input') as deliver:
            run.submit_input((400, 240, False), 10)
        deliver.assert_called_once_with((400, 240, False), 10)
        self.assertFalse(run.phone_port.video_paused)
        self.assertGreater(run.phone_port.next_tick, 10)
        run.phone_port.focus, run.phone_port.in_flight = 2, object()
        run.contact(((600, 260, 1),))
        self.assertEqual(run.pointer.get_nowait(), (600, 260, True))


if __name__ == '__main__':
    unittest.main()
