from pathlib import Path
from queue import Empty, SimpleQueue
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from gd13my_disk_state import persistent_diska
from gd13my_guest_clock import UTC_PLACEHOLDER
from gd13my_mmio import DebugUart, MicomCdp, OmapUart, ReadOnlyHsMmc
from gd13my_radio import VirtualRadio
from view_gd13my import (
    AppPartitionOverlay, NAVIGATION_MENU_ACK, PROJECTION_RELEASED, USB_RECOVERY_LIMIT,
    USB_SESSION_READY, USB_TEST_FAILURE, USB_TEST_READY, USB_TEST_SUCCESS, ViewerMessages, WindowedRun,
    append_rotating_log, navigation_consent_enabled, navigation_consent_point,
)


class Gd13myWindowInputTests(unittest.TestCase):
    def test_raised_consent_has_its_own_hit_point_and_keeps_centered_fallback(self):
        for y, point in ((-15, (400, 390)), (0, (400, 420))):
            with self.subTest(offset=y):
                pixels = {(368,390+y): b'\x18\x49\x84', (433,402+y): b'\xf7\xfb\xff',
                          (355,409+y): b'\x18\x41\x7b', (398,398+y): b'\xbd\xe7\xff',
                          (390,358): b'\x10\x1c\x31'}
                display = Mock()
                display.scanout_matches.side_effect = lambda w,h,samples: (
                    (w,h) == (800,480) and all(pixels.get((x,y)) == color for x,y,color in samples))
                self.assertEqual(navigation_consent_point(display), point)

    def test_automated_consent_waits_for_navigation_registration_and_the_new_prompt(self):
        display = Mock()
        display.scanout_matches.return_value = True
        prompt = b'Showing NAVI AGREE BUTTON'
        registration = b'Complete register process  Navi'
        self.assertIsNone(navigation_consent_point(display, prompt))
        self.assertIsNone(navigation_consent_point(display, prompt + b'\n' + registration))
        display.scanout_matches.assert_not_called()
        self.assertEqual(navigation_consent_point(display, registration + b'\n' + prompt),(400,390))

    def test_split_navigation_registration_still_requires_prompt_and_enabled_pixels(self):
        display = Mock()
        prompt = b'Showing NAVI AGREE BUTTON'
        registered = b'Complete Register process -- PATH_Navi in CStateRun'
        self.assertIsNone(navigation_consent_point(display, prompt))
        self.assertIsNone(navigation_consent_point(display, registered))
        display.scanout_matches.assert_not_called()
        display.scanout_matches.return_value = False
        self.assertIsNone(navigation_consent_point(display, prompt + b'\n' + registered))
        display.scanout_matches.return_value = True
        self.assertEqual(navigation_consent_point(display,prompt + b'\n' + registered),(400,390))

    def test_automated_consent_matches_both_enabled_warning_themes(self):
        enabled = {(367, 420): b'\0\0\0', (395, 430): b'\0\0\0',
                   (431, 440): b'\0\0\0', (400, 409): b'\xce\xd7\xde'}
        for panel, ink, expected in (
            (b'\x08\x18\x31', b'\0\0\0', True),
            (b'\x10\x24\x39', b'\0\0\0', True),
            (b'\x10\x24\x39', b'\x70\x70\x70', False),
            (b'\x20\x20\x20', b'\0\0\0', False),
        ):
            with self.subTest(panel=panel, ink=ink):
                pixels = enabled | {(400, 379): panel, (367, 420): ink}
                display = Mock()
                display.scanout_matches.side_effect = lambda w, h, samples: (
                    (w, h) == (800, 480)
                    and all(pixels.get((x, y)) == rgb for x, y, rgb in samples)
                )
                self.assertEqual(navigation_consent_enabled(display), expected)

    def test_lcd_and_map_backlogs_collapse_without_dropping_control_messages(self):
        messages = ViewerMessages()
        for index in range(200):
            messages.put(('frame', index))
            messages.put(('map', index))
        messages.put(('stopped', 'guest_stopped'))
        self.assertEqual(messages.get_nowait(), ('frame', 199))
        self.assertEqual(messages.get_nowait(), ('map', 199))
        self.assertEqual(messages.get_nowait(), ('stopped', 'guest_stopped'))
        with self.assertRaises(Empty):
            messages.get_nowait()

    def test_navigation_assist_accepts_saved_calibration_after_av_registration(self):
        av = b'Complete register process -- PATH_Av'
        saved = b'Calib Sysinit FileSize = 82\r\nCalib Sysinit BuffLen = 78\r\n'
        wizard_saved = b'Calib Sysinit FileSize = 84\r\nCalib Sysinit BuffLen = 80\r\n'
        for log, expected in ((saved + av, True), (b'Calib file write BuffLen' + av, True),
                              (wizard_saved + av, True), (wizard_saved.replace(b'80', b'78') + av, False),
                              (saved, False), (saved + av + b'Run Touch_Calib.EXE', False),
                              (b'Calib Sysinit FileSize = 82' + av, False)):
            with self.subTest(log=log):
                run = WindowedRun.__new__(WindowedRun)
                run.assist_navi_start = True
                run.uart = SimpleNamespace(output=log)
                run.cpu, run.micom = Mock(), Mock()
                run.start_navigation()
                self.assertEqual(run.micom.reply.called, expected)
                self.assertEqual(run.assist_navi_start, not expected)

    def setUp(self):
        self.run = WindowedRun.__new__(WindowedRun)
        self.run._native_clock = None
        self.run.dma = None
        self.run.menu_button = Event()
        self.run.menu_button.set()
        self.run.menu_sent = None
        self.run.menu_slow = False
        self.run.usb_recovery_attempts = 0
        self.run.navigation_ready = False
        self.run.messages = SimpleQueue()
        self.run.micom = MicomCdp(OmapUart())
        self.run.uart = SimpleNamespace(output=bytearray(NAVIGATION_MENU_ACK))
        self.run.lcd_blit_offset = self.run.lcd_blit_serial_length = 0

    def test_aa_diagnostics_survive_uart_cap_and_cap_loss_is_explicit(self):
        with TemporaryDirectory() as directory:
            run = WindowedRun.__new__(WindowedRun)
            run.output = Path(directory) / 'live9-session'
            run.uart = DebugUart(trace_limit=8, diagnostic_limit=128)
            run.serial_length = 0
            run.serial_truncated_seen = 0
            run.diagnostic_dropped_seen = 0
            payload = b'0123456789\r\nI30_AA_DIAG event=discovery_response\r\n'
            for byte in payload:
                run.uart.write(0, 1, byte)

            run.flush_serial()

            self.assertEqual(run.output.with_suffix('.serial.log').read_bytes(), payload[:8])
            diagnostic = run.output.with_suffix('.android-auto.log').read_bytes()
            self.assertIn(b'I30_AA_DIAG event=discovery_response\r\n', diagnostic)
            self.assertIn(b'I30_AA_DIAG host.serial_trace_cap', diagnostic)
            self.assertIn(f'dropped={len(payload) - 8}'.encode(), diagnostic)

    def test_android_auto_diagnostic_file_rotates_with_bounded_backups(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'aa.log'
            append_rotating_log(path, b'12345', max_bytes=5, backups=1)
            append_rotating_log(path, b'67890', max_bytes=5, backups=1)

            self.assertEqual(path.read_bytes(), b'67890')
            self.assertEqual(path.with_name('aa.1.log').read_bytes(), b'12345')

    def test_early_menu_request_waits_for_navigation_and_a_fresh_ack(self):
        self.run.service_menu_button(1)
        self.assertTrue(self.run.menu_button.is_set())
        self.assertFalse(self.run.micom.uart.input)
        self.run.navigation_ready = True
        self.run.service_menu_button(2)
        self.assertFalse(self.run.menu_button.is_set())
        self.assertEqual(bytes(self.run.micom.uart.input), bytes.fromhex(
            '16 00 e0 02 1b 02 fb 16 01 60 02 1e 01 7c'
        ))
        self.run.service_menu_button(3)
        self.assertIsNotNone(self.run.menu_sent)
        self.run.service_menu_button(33)
        self.assertTrue(self.run.menu_slow)
        self.run.uart.output.extend(NAVIGATION_MENU_ACK)
        self.run.service_menu_button(34)
        self.assertIsNone(self.run.menu_sent)
        self.assertEqual(self.run.messages.get()[1], 'F2 전송 완료 · 순정 내비 응답 확인 중')
        self.assertEqual(self.run.messages.get()[1], 'F2 전송 완료 · 순정 내비 응답이 늦음')
        self.assertEqual(self.run.messages.get()[1], '순정 내비가 F2 입력을 처리함')

    def test_navigation_ready_after_consent_and_return_from_av(self):
        self.run.wait_for_navigation = True
        returned = b'MAIN mode ACK from APP ---Request mode: 0x2,  Current App 0x3 <-- 0x2 '
        self.run.uart.output[:] = returned
        self.assertFalse(self.run.has_navigation())
        self.run.uart.output[:] = b'CMAP::APP_AGREE_NAVI2CUBIS()\r\n' + returned
        self.assertTrue(self.run.has_navigation())
        self.run.uart.output[:] = b'MAIN mode ACK from APP ---Request mode: 0x0,  Current App 0x2 <-- 0x2 '
        self.assertTrue(self.run.has_navigation())

    def test_radio_pcm_deadlines_do_not_depend_on_guest_progress(self):
        self.run.radio = VirtualRadio()
        self.run.radio.monitor = self.run.radio.selected = True
        self.run.radio_station = None
        self.run.audio_output = Mock()
        deadline = self.run.service_radio_audio(5.0)
        self.assertGreater(deadline, 5.0)
        self.run.service_radio_audio(deadline)
        self.assertEqual(self.run.audio_output.push_virtual_radio.call_count, 2)
        self.run.radio.selected = False
        self.assertIsNone(self.run.service_radio_audio(deadline))
        self.run.audio_output.change_virtual_radio.assert_called_with(False)

    def test_pending_touch_does_not_block_menu_delivery(self):
        self.run.navigation_ready = True
        self.run.clock_units = self.run.next_poll_units = self.run.next_touch_tick = 0
        self.run.closing = Event()
        self.run.touch = SimpleNamespace(pending=1)
        self.run.phone_port = None
        self.run.controls = None
        self.run.display = SimpleNamespace(active=None)
        self.run.next_serial_time = float('inf')
        self.run.poll_devices(None)
        self.assertTrue(self.run.micom.uart.input)
        self.assertEqual(self.run.touch.pending, 1)

    def test_stock_source_panel_sends_one_micom_selection_per_press(self):
        frames = {'phone': '16 00 e0 02 1b 04 fd',
                  'media': '16 00 e0 02 14 a5 53 16 01 e0 02 1b 03 fb',
                  'dmb': '16 00 e0 02 14 b8 4e 16 01 e0 02 1b 03 fb',
                  'radio': '16 00 e0 02 14 71 87 16 01 e0 02 1b 03 fb'}
        for name, expected in frames.items():
            with self.subTest(name=name):
                self.run.controls = SimpleQueue()
                self.run.micom = MicomCdp(OmapUart())
                self.run.projection = Mock()
                for pressed in (False, True, True, False, False):
                    self.run.controls.put((name, pressed))
                    self.assertTrue(self.run.service_panel())
                    if pressed:
                        self.assertFalse(self.run.micom.uart.input)
                self.assertEqual(bytes(self.run.micom.uart.input), bytes.fromhex(expected))
                self.run.projection.queue.assert_not_called()

    def test_usb_driver_registration_reenumerates_once_even_across_serial_chunks(self):
        self.run.phone_port = Mock()
        self.run.usb_test_offset = 0
        self.run.uart.output.extend(USB_TEST_READY[:10])
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_not_called()
        self.run.uart.output.extend(USB_TEST_READY[10:])
        self.run.service_usb_test()
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_called_once_with()

    def test_lowering_usb_clock_preserves_ticks_and_reschedules_both_polls(self):
        self.run.clock_units = 640_000_000
        self.run.irq_poll_at = self.run.next_poll_units = self.run.clock_units + 1024
        self.run.usb_clock_units = 12_000_000
        with patch('view_gd13my.emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND', 64_000_000):
            prior_ticks = self.run.clock_ticks()
            self.run.use_usb_clock()
            self.assertEqual(self.run.clock_ticks(), prior_ticks)
        self.assertEqual(self.run.clock_units, 120_000_000)
        self.assertEqual(self.run.next_poll_units, self.run.clock_units)
        self.assertEqual(self.run.irq_poll_at, self.run.clock_units)

    def test_projection_claims_once_after_complete_ce_usb_success(self):
        self.run.phone_port = Mock()
        self.run.usb_test_offset = 0
        self.run.projection = Mock(running=False)
        self.run.uart.output.extend(USB_TEST_READY + USB_TEST_SUCCESS[:-1])
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_called_once_with()
        self.run.phone_port.take_projection_link.assert_not_called()
        self.run.uart.output.extend(USB_TEST_SUCCESS[-1:])
        self.run.service_usb_test()
        self.run.projection.start.assert_called_once_with(self.run.phone_port.take_projection_link.return_value)
        self.run.projection.running = True
        self.run.uart.output.extend(USB_TEST_READY)
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_called_once_with()
        self.run.phone_port.take_projection_link.assert_called_once_with()

    def test_unexpected_projection_release_rearms_usb_with_bounded_retries(self):
        self.run.phone_port = Mock()
        self.run.projection = Mock(running=True)
        self.run.projection.stop = Event()
        self.run.usb_test_offset = 0
        for attempt in range(1, USB_RECOVERY_LIMIT + 1):
            self.run.uart.output.extend(PROJECTION_RELEASED)
            self.run.service_usb_test()
            self.assertEqual(self.run.usb_recovery_attempts, attempt)
        self.assertEqual(self.run.phone_port.reconnect.call_count, USB_RECOVERY_LIMIT)
        self.run.uart.output.extend(PROJECTION_RELEASED)
        self.run.service_usb_test()
        self.assertEqual(self.run.phone_port.reconnect.call_count, USB_RECOVERY_LIMIT)
        self.run.uart.output.extend(b'i30 CE authenticated service discovery completed.\r\n')
        self.run.service_usb_test()
        self.assertEqual(self.run.usb_recovery_attempts, USB_RECOVERY_LIMIT)
        self.run.uart.output.extend(USB_SESSION_READY)
        self.run.service_usb_test()
        self.assertEqual(self.run.usb_recovery_attempts, 0)
        self.run.uart.output.extend(PROJECTION_RELEASED)
        self.run.service_usb_test()
        self.assertEqual(self.run.phone_port.reconnect.call_count, USB_RECOVERY_LIMIT + 1)

    def test_initial_usb_version_failure_restarts_guest_usb_with_bounded_retries(self):
        self.run.phone_port = Mock()
        self.run.projection = None
        self.run.usb_test_offset = 0
        for attempt in range(1, USB_RECOVERY_LIMIT + 1):
            self.run.uart.output.extend(USB_TEST_FAILURE)
            self.run.service_usb_test()
            self.assertEqual(self.run.usb_recovery_attempts, attempt)
        self.assertEqual(self.run.phone_port.reconnect.call_count, USB_RECOVERY_LIMIT)
        self.run.uart.output.extend(USB_TEST_FAILURE)
        self.run.service_usb_test()
        self.assertEqual(self.run.phone_port.reconnect.call_count, USB_RECOVERY_LIMIT)

    def test_initial_usb_version_failure_respects_explicit_user_stop(self):
        self.run.phone_port = Mock()
        self.run.projection = Mock(running=False)
        self.run.projection.stop = Event()
        self.run.projection.stop.set()
        self.run.usb_test_offset = 0
        self.run.uart.output.extend(USB_TEST_FAILURE)
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_not_called()
        self.assertEqual(self.run.usb_recovery_attempts, 0)

    def test_user_requested_projection_stop_does_not_rearm_usb(self):
        self.run.phone_port = Mock()
        self.run.projection = Mock(running=True)
        self.run.projection.stop = Event()
        self.run.projection.stop.set()
        self.run.usb_test_offset = 0
        self.run.uart.output.extend(PROJECTION_RELEASED)
        self.run.service_usb_test()
        self.run.phone_port.reconnect.assert_not_called()
        self.assertEqual(self.run.usb_recovery_attempts, 0)


class Gd13myDiskStateTests(unittest.TestCase):
    def test_diska_slice_can_keep_only_the_identical_stock_mbr(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, app = root / 'media.img', root / 'app.img'
            contents = bytearray(4 * 512)
            contents[450] = contents[466] = 0x0c
            struct.pack_into('<II', contents, 454, 1, 2)
            struct.pack_into('<II', contents, 470, 3, 1)
            contents[510:512] = b'\x55\xaa'
            contents[1536:] = b'm' * 512
            media.write_bytes(contents)
            app.write_bytes(contents[:1536])
            with media.open('rb') as original, app.open('rb') as compact:
                backing = AppPartitionOverlay(original, compact)
                backing.seek(1536)
                self.assertEqual(backing.read(512), b'm' * 512)
            contents[470] = 4
            app.write_bytes(contents[:1536])
            with media.open('rb') as original, app.open('rb') as compact:
                with self.assertRaisesRegex(ValueError, 'compact image'):
                    AppPartitionOverlay(original, compact)

    def test_host_utc_refreshes_without_changing_persistent_image_identity(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, app, state = (root / name for name in ('media.img', 'app.img', 'state.sqlite3'))
            contents = bytearray(4 * 512)
            contents[450] = 0x0c
            struct.pack_into('<II', contents, 454, 1, 2)
            contents[510:512] = b'\x55\xaa'
            contents[1024:1024 + len(UTC_PLACEHOLDER)] = UTC_PLACEHOLDER
            media.write_bytes(contents)
            app.write_bytes(contents[:1536])
            for boot in (1, 2):
                utc = b'I30UTC01' + bytes([boot]) * 16
                with media.open('rb') as original, app.open('rb') as compact:
                    backing = AppPartitionOverlay(original, compact)
                    card = ReadOnlyHsMmc(backing, first_lba=100)
                    with persistent_diska(state, card) as restored, patch('view_gd13my.utc_mailbox', return_value=utc):
                        self.assertEqual(restored, boot - 1)
                        backing.enable_host_utc(1024)
                        backing.seek(1020)
                        self.assertEqual(backing.read(40), bytes(4) + utc + bytes(12))
                        card.overlay[101] = b'x' * 512
            self.assertEqual(app.read_bytes(), contents[:1536])

    def test_disk_state_restores_only_diska_and_reserves_one_writer(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / 'bench.img'
            state = root / 'bench.sqlite3'
            media = bytearray(5 * 512)
            media[450] = 0x0c
            struct.pack_into('<II', media, 454, 1, 2)
            media[510:512] = b'\x55\xaa'
            image.write_bytes(media)
            with image.open('rb') as backing:
                card = ReadOnlyHsMmc(backing, first_lba=100)
                with persistent_diska(state, card) as restored:
                    self.assertEqual(restored, 0)
                    card.overlay.update({100: b'm' * 512, 101: b'a' * 512, 103: b'b' * 512})
                    with self.assertRaisesRegex(ValueError, 'Could not open or save DiskA state'):
                        with persistent_diska(state, ReadOnlyHsMmc(backing, first_lba=100)):
                            self.fail('Opened a second writer')
                next_boot = ReadOnlyHsMmc(backing, first_lba=100)
                with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                    with persistent_diska(state, next_boot) as restored:
                        self.assertEqual(restored, 1)
                        self.assertEqual(next_boot.overlay, {101: b'a' * 512})
                        next_boot.overlay[101] = b'x' * 512
                        raise RuntimeError('interrupted')
                final_boot = ReadOnlyHsMmc(backing, first_lba=100)
                with persistent_diska(state, final_boot):
                    self.assertEqual(final_boot.overlay, {101: b'a' * 512})
            self.assertEqual(image.read_bytes(), media)
            media[512] = 1
            image.write_bytes(media)
            with image.open('rb') as backing:
                with self.assertRaisesRegex(ValueError, 'different image'):
                    with persistent_diska(state, ReadOnlyHsMmc(backing, first_lba=100)):
                        self.fail('Applied saved sectors to a different base')

    def test_disk_state_migrates_and_restores_diska3_without_map_sectors(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            image, state = root / 'bench.img', root / 'bench.sqlite3'
            media = bytearray(8 * 512)
            media[450] = 0x0c
            struct.pack_into('<II', media, 454, 1, 2)
            media[510:512] = b'\x55\xaa'
            image.write_bytes(media)
            with image.open('rb') as backing:
                card = ReadOnlyHsMmc(backing, first_lba=100)
                with persistent_diska(state, card):
                    card.overlay[101] = b'a' * 512

            media[466] = media[482] = 0x0c
            struct.pack_into('<II', media, 470, 3, 2)
            struct.pack_into('<II', media, 486, 5, 2)
            image.write_bytes(media)
            with image.open('rb') as backing:
                card = ReadOnlyHsMmc(backing, first_lba=100)
                with persistent_diska(state, card) as restored:
                    self.assertEqual(restored, 1)
                    card.overlay.update({103: b'm' * 512, 105: b's' * 512})
                restarted = ReadOnlyHsMmc(backing, first_lba=100)
                with persistent_diska(state, restarted) as restored:
                    self.assertEqual(restored, 2)
                    self.assertEqual(restarted.overlay, {101: b'a' * 512, 105: b's' * 512})

            self.assertEqual(image.read_bytes(), media)
            media[5 * 512] = 1
            image.write_bytes(media)
            with image.open('rb') as backing:
                card = ReadOnlyHsMmc(backing, first_lba=100)
                with self.assertRaisesRegex(ValueError, 'different image'):
                    with persistent_diska(state, card):
                        self.fail('Applied saved settings to a different base')
