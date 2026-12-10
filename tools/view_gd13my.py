"""Show the GD13MY guest's LCD framebuffer in a Windows desktop window."""

import argparse
from contextlib import nullcontext
from datetime import datetime
import json
from math import ceil, isfinite
from pathlib import Path
from queue import Empty, SimpleQueue
from os import fstat
import re
import struct
import sys
from threading import Event, Lock, Thread
from time import monotonic, process_time
import tkinter as tk
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC

import emulate_gd13my
from emulate_gd13my import KernelRun, ROM_PATH, ROOT, TIMER_HZ, ReadOnlyHsMmc
from gd13my_arm import RM, instruction, translate
from gd13my_disk_state import persistent_diska
from gd13my_guest_clock import UTC_PLACEHOLDER, utc_mailbox
from gd13my_mmio import MicomCdp, TouchController


BOOT_DIR = ROOT / 'build/gd13my-boot'
DISK_START_LBA = 131070
TOUCH_SAMPLE_TICKS = 660  # Repeat a held contact about every 20 ms of guest time.
NAVIGATION_MENU_PACKET = b'\x60\x02\x1e\x01'
NAVIGATION_START_PACKET = b'\xe0\x02\x04\x02'
NAVIGATION_READY = b'MAIN mode ACK from APP ---Request mode: 0x0,  Current App 0x2 <-- 0x2'
NAVIGATION_AGREED = b'CMAP::APP_AGREE_NAVI2CUBIS()'
NAVIGATION_RETURN_READY = re.compile(
    rb'MAIN mode ACK from APP ---Request mode: 0x2,  Current App 0x[0-9a-fA-F]+ <-- 0x2\b'
)
NAVIGATION_MENU_ACK = b'CMAP::OnHardKey_NAVIMENU()'
NAVIGATION_CONSENT_ENABLED = ((367, 420, b'\0\0\0'), (395, 430, b'\0\0\0'), (431, 440, b'\0\0\0'),
                              (400, 409, b'\xce\xd7\xde'), (400, 379, b'\x08\x18\x31'))
# Both .061 themes draw the same enabled button with black ink. The new
# warning bitmap changes the panel pixel just above it.
NAVIGATION_CONSENT_RESTYLED = (*NAVIGATION_CONSENT_ENABLED[:-1], (400, 379, b'\x10\x24\x39'))
# Strict ready-state signature from the WinCE scanout of the centered navy layout.
NAVIGATION_CONSENT_NAVY = ((350, 394, b'\x7b\xbe\xff'), (368, 400, b'\x18\x49\x84'),
                           (433, 412, b'\xf7\xfb\xff'), (355, 419, b'\x18\x41\x7b'),
                           (390, 358, b'\x10\x1c\x31'))
NAVIGATION_CONSENT_NAVY_APPROVED = ((368, 390, b'\x18\x49\x84'), (433, 402, b'\xf7\xfb\xff'),
                                    (355, 409, b'\x18\x41\x7b'), (398, 398, b'\xbd\xe7\xff'),
                                    (390, 358, b'\x10\x1c\x31'))
NAVIGATION_CONSENT_TAP = (400, 420)
NAVIGATION_CONSENT_NAVY_RAISED = (
    *((x, y - 15, color) for x, y, color in NAVIGATION_CONSENT_NAVY_APPROVED[:-1]),
    NAVIGATION_CONSENT_NAVY_APPROVED[-1],
)
USB_TEST_READY = b'i30 USB attach ready. Connect Samsung phone.'
USB_TEST_SUCCESS = b'Phone answered the Android Auto version request.\r\n'
USB_TEST_FAILURE = b'USB accessory found, but the version request failed.\r\n'


def navigation_consent_point(display, serial=None):
    if serial is not None:
        prompt = b'Showing NAVI AGREE BUTTON'
        legacy_registration = serial.find(b'Complete register process  Navi')
        legacy_ready = legacy_registration >= 0 and serial.find(prompt, legacy_registration) >= 0
        # In the .061 split-registration path the warning is drawn first,
        # then SysMag registers PATH_Navi. The enabled scanout still gates input.
        path_ready = prompt in serial and b'Complete Register process -- PATH_Navi in CStateRun' in serial
        if not (legacy_ready or path_ready):
            return None
    if display.scanout_matches(800, 480, NAVIGATION_CONSENT_NAVY_RAISED):
        return 400, 390
    if any(display.scanout_matches(800, 480, pixels) for pixels in (
            NAVIGATION_CONSENT_ENABLED, NAVIGATION_CONSENT_RESTYLED,
            NAVIGATION_CONSENT_NAVY, NAVIGATION_CONSENT_NAVY_APPROVED)):
        return NAVIGATION_CONSENT_TAP
    return None


def navigation_consent_enabled(display):
    return navigation_consent_point(display) is not None


class IgnoreViewerMessages:
    """Discard desktop frames and status updates when no viewer consumes them."""

    def put(self, _message):
        pass


USB_AUTH_STATUS = {
    b'i30 CE TLS waiting for enrolled trust material.': '실폰 버전 확인 · 헤드유닛 인증 자료 미등록',
    b'i30 CE TLS guest UTC unavailable or invalid.': 'WinCE UTC 시각을 읽지 못했거나 시각이 유효하지 않음',
    b'i30 CE TLS trust CA missing, unreadable or invalid.': 'WinCE TLS 신뢰 CA 파일 확인 필요',
    b'i30 CE TLS peer hostname or fingerprint configuration invalid.': '폰 인증서 이름 또는 지문 설정 확인 필요',
    b'i30 CE TLS head unit certificate missing, unreadable or invalid.': '헤드유닛 인증서 파일 확인 필요',
    b'i30 CE TLS head unit certificate is not yet valid at guest UTC.': 'WinCE 시각이 헤드유닛 인증서 유효 시작일 이전임',
    b'i30 CE TLS head unit certificate expired at guest UTC.': 'WinCE 시각에서 헤드유닛 인증서가 만료됨',
    b'i30 CE TLS head unit RSA key missing, unreadable or invalid.': '헤드유닛 RSA 키 파일 확인 필요',
    b'i30 CE TLS head unit certificate and RSA key do not match.': '헤드유닛 인증서와 RSA 키 불일치',
    b'i30 CE TLS phone certificate rejected at guest UTC.': 'WinCE 시각 기준으로 폰 인증서 유효기간 검증 실패',
    b'i30 CE TLS phone certificate trust or peer identity rejected.': '폰 인증서 신뢰 체인 또는 이름·지문 검증 실패',
    b'i30 CE TLS phone certificate hostname does not match.': '등록한 폰 인증서 이름 불일치',
    b'i30 CE TLS phone certificate fingerprint does not match.': '등록한 폰 인증서 지문 불일치',
    b'i30 CE TLS phone certificate chain has no trusted anchor.': 'WinCE가 폰 인증서 체인을 신뢰하지 않음',
    b'i30 CE TLS phone rejected the head unit certificate chain (unknown CA).': '폰이 헤드유닛 인증서 발급자를 신뢰하지 않음',
    b'i30 CE TLS phone sent a fatal alert.': '폰이 TLS 연결을 종료함 · UART의 TLS 경고 코드 확인',
    b'i30 CE TLS USB read interrupted while waiting for the phone.': 'TLS 도중 폰의 USB 응답을 받지 못함',
    b'i30 CE TLS USB write interrupted.': 'TLS 메시지 USB 전송 실패',
    b'i30 CE TLS invalid Android Auto handshake frame.': 'Android Auto TLS 프레임 형식 오류',
    b'i30 CE TLS protocol version rejected.': 'TLS 프로토콜 버전 거부',
    b'i30 CE TLS cipher suite rejected.': 'TLS 암호 스위트 거부',
    b'i30 CE TLS unexpected handshake record or message.': '예상하지 않은 TLS 핸드셰이크 레코드 또는 메시지',
    b'i30 CE TLS engine stopped during handshake.': 'WinCE에서 TLS 처리 중단 · UART의 BearSSL 오류 코드 확인',
    b'i30 CE failed to set emulator UTC.': 'WinCE 가상 시계 초기화 실패',
    b'i30 CE TLS configuration rejected.': 'WinCE TLS 인증 설정을 읽거나 검증하지 못함',
    b'i30 CE TLS handshake rejected or interrupted.': 'WinCE TLS 연결 거부 또는 중단',
    b'i30 CE service discovery incomplete.': 'WinCE Android Auto 서비스 협상 중단',
    b'i30 CE authenticated service discovery completed.': 'WinCE 인증 및 서비스 탐색 완료 · 영상 출력권 대기',
    b'i30 CE projection frame presented.': 'WinCE에서 Android Auto 영상 프레임 표시',
    b'i30 CE projection yielded to the stock display.': '순정 화면 우선 · Android Auto 영상 일시 중지',
    b'i30 CE projection resumed on its authorized surface.': '순정 화면 해제 · Android Auto 영상 재개',
    b'i30 CE projection released the display.': 'WinCE Android Auto 영상 종료',
}

AA_DIAGNOSTIC_FILE_BYTES = 2 * 1024 * 1024
AA_DIAGNOSTIC_BACKUPS = 3


def append_rotating_log(path, data, *, max_bytes=AA_DIAGNOSTIC_FILE_BYTES,
                        backups=AA_DIAGNOSTIC_BACKUPS):
    if not data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size + len(data) > max_bytes:
        for index in range(backups, 0, -1):
            destination = path.with_name(f'{path.stem}.{index}{path.suffix}')
            source = path if index == 1 else path.with_name(f'{path.stem}.{index - 1}{path.suffix}')
            if source.exists():
                if destination.exists():
                    destination.unlink()
                source.replace(destination)
    with path.open('ab') as stream:
        stream.write(data)
USB_MARKERS = (USB_TEST_READY, USB_TEST_SUCCESS, USB_TEST_FAILURE, *USB_AUTH_STATUS)
USB_TEST_EVENT = re.compile(b'|'.join(re.escape(marker) for marker in USB_MARKERS))
LCD_BLIT_EVENT = re.compile(rb'i30 LCD blit (begin|end)\r*\n')
USB_TEST_TAIL = max(map(len, USB_MARKERS)) - 1
PROJECTION_RELEASED = b'i30 CE projection released the display.'
USB_SESSION_READY = b'i30 CE projection frame presented.'
USB_RECOVERY_LIMIT = 3
NAVIGATION_KEYS = {
    'position': (b'\x60\x02\x1f\x01', '현위치'),
    'destination': (b'\x60\x02\x38\x01', '목적지'),
}
VOLUME_STEPS = {'volume_down': -1, 'volume_up': 1}
STOCK_SOURCE_LABELS = {'phone': '폰', 'media': '미디어 (iPod)', 'dmb': 'DMB', 'radio': '라디오'}


class ViewerMessages:
    """Keep only the newest pending LCD and map frames for the Tk thread."""

    def __init__(self):
        self.queue = SimpleQueue()
        self.frames = {}
        self.lock = Lock()

    def put(self, message):
        kind, payload = message
        if kind not in ('frame', 'map'):
            self.queue.put(message)
            return
        with self.lock:
            if kind not in self.frames:
                self.queue.put((kind, None))
            self.frames[kind] = payload

    def get_nowait(self):
        kind, payload = self.queue.get_nowait()
        if kind in ('frame', 'map'):
            with self.lock:
                payload = self.frames.pop(kind)
        return kind, payload


class AppPartitionOverlay:
    """Read DiskA from a compact bench image and the other sectors from the full image."""

    def __init__(self, media, app):
        self.media, self.app = media, app
        media.seek(0)
        app.seek(0)
        base_mbr, app_mbr = media.read(512), app.read(512)
        if (len(base_mbr) != 512 or len(app_mbr) != 512 or base_mbr[510:] != b'\x55\xaa' or
                app_mbr[510:] != b'\x55\xaa' or base_mbr[446:462] != app_mbr[446:462] or base_mbr[450] != 0x0c):
            raise ValueError('APP overlay and full media must have the same first FAT32 partition')
        start, sectors = struct.unpack_from('<II', base_mbr, 454)
        self.start, self.end = start * 512, (start + sectors) * 512
        # A DiskA slice can retain the original MBR for byte-for-byte audits.
        # Maps and settings beyond the end of the slice are read from full media.
        partition_table_matches = app_mbr == base_mbr or not any(app_mbr[462:510])
        if (not start or not sectors or self.end > fstat(media.fileno()).st_size or
                self.end != fstat(app.fileno()).st_size or not partition_table_matches):
            raise ValueError('Expected a compact image containing only the original DiskA partition')
        self.position = 0
        self.utc_offset = None

    def enable_host_utc(self, offset):
        if offset % 512 or not self.start <= offset <= self.end - len(UTC_PLACEHOLDER):
            raise ValueError('Invalid DiskA UTC mailbox offset')
        self.app.seek(offset)
        if self.app.read(len(UTC_PLACEHOLDER)) != UTC_PLACEHOLDER:
            raise ValueError('DiskA does not contain the reserved UTC mailbox at this offset')
        self.utc_offset = offset

    def fileno(self):
        return self.media.fileno()

    def seek(self, offset):
        self.position = offset

    def read(self, size):
        start = self.position
        end = self.position + size
        chunks = []
        while self.position < end:
            if self.position < self.start:
                stream, limit = self.media, self.start
            elif self.position < self.end:
                stream, limit = self.app, self.end
            else:
                stream, limit = self.media, end
            stream.seek(self.position)
            count = min(end, limit) - self.position
            data = stream.read(count)
            chunks.append(data)
            self.position += len(data)
            if len(data) != count:
                break
        data = b''.join(chunks)
        if self.utc_offset is None:
            return data
        first = max(start, self.utc_offset)
        last = min(start + len(data), self.utc_offset + len(UTC_PLACEHOLDER))
        if first >= last:
            return data
        mailbox = utc_mailbox()
        return data[:first - start] + mailbox[first - self.utc_offset:last - self.utc_offset] + data[last - start:]


class WindowedRun(KernelRun):
    projection = None
    gnss = None
    bluetooth = None
    guest_vid1 = None
    rear_camera = None
    vehicle_sensors = None
    radio = None
    dmb = None

    def __init__(self, image, card, messages, pointer, menu_button, closing, output, *, omap_public_rom=None,
                 display_mode=3, assist_navi_start=False, assist_touch_calibration=False, phone_port=None,
                 controls=None, projection=None, auto_calibrate=False, boot_trace=False, usb_clock_units=None,
                 live_png=False, musb=None, micom_version=None, rtc=None, virtual_gps=False,
                 virtual_bluetooth=False, virtual_camera=False, gps_pulses_per_km=4000, virtual_radio=False,
                 virtual_dmb=False, dmb_transport=b'', gps_protocol='nmea', dmb_connected=True):
        self.touch = TouchController()
        self.gps_uart = None
        self.gps_protocol = gps_protocol
        gnb = None
        if virtual_gps:
            from gd13my_gnss import VehiclePulseInput, VirtualGnb, VirtualGnss
            from gd13my_mmio import OmapUart

            if gps_protocol == 'gnb':
                self.gnss = gnb = VirtualGnb()
            else:
                self.gnss = VirtualGnss()
            self.gps_uart = OmapUart()
            self.vehicle_sensors = VehiclePulseInput(gps_pulses_per_km)
        if virtual_bluetooth:
            from gd13my_bluetooth import VirtualParrot

            self.bluetooth = VirtualParrot()
        if virtual_camera:
            from gd13my_camera import CameraIsp

            self.rear_camera = CameraIsp()
        if virtual_radio:
            from gd13my_radio import VirtualRadio

            self.radio = VirtualRadio()
            self.radio_ui_revision = -1
        if virtual_dmb:
            from gd13my_dmb_tuner import IncDmbTuner

            self.dmb = {0x40: IncDmbTuner(transport=dmb_transport), 0x41: IncDmbTuner(primary=False)}
            for tuner in self.dmb.values():
                tuner.configure(dmb_connected)
        super().__init__(image, 'gd13my', 'boot', guest_exceptions=True, virtual_timer=True,
                         card=card, display=True, timer_irq=True, boot_trace=boot_trace, touch=self.touch,
                         omap_public_rom=omap_public_rom, musb=phone_port.controller if phone_port else musb,
                         rtc=rtc, uart2=self.gps_uart, bluetooth=self.bluetooth, camera=self.rear_camera,
                         vehicle_sensors=self.vehicle_sensors, dmb=self.dmb, gnb=gnb)
        self.phone_port = phone_port
        self.usb_clock_units = usb_clock_units
        self.projection = projection
        self.controls = controls
        self.audio_output = None
        self.radio_station = None
        uart1 = self.irq_controller.sources[72]
        self.micom = MicomCdp(uart1, display_mode=display_mode, version=micom_version, radio=self.radio)
        uart1.peer = self.micom.receive
        self.messages = messages
        self.frame_poll_interval = 0.15 if isinstance(messages, IgnoreViewerMessages) else 1 / 30
        self.pointer = pointer
        self.menu_button = menu_button
        self.closing = closing
        self.output = output
        self.next_poll_units = 0
        self.boot_started = monotonic()
        self.boot_timings = {}
        self.next_frame_time = 0
        self.next_serial_time = 0
        self.serial_length = 0
        self.serial_truncated_seen = 0
        self.diagnostic_dropped_seen = 0
        self.usb_test_offset = 0
        self.usb_auth_status = None
        self.usb_recovery_attempts = 0
        self.next_touch_tick = 0
        self.held_contact = None
        self.last_frame = None
        self.sample_performance = False
        self.stock_renderer = None
        self.last_frame_size = None
        self.live_png = live_png
        self.lcd_blit_offset = 0
        self.lcd_blit_serial_length = 0
        self.lcd_blit_active = False
        self.lcd_blit_started = None
        self.lcd_blits = {'completed': 0, 'deferred_polls': 0, 'sampled_wall_seconds': 0.0}
        self.ready_ticks = None
        self.lcd_stats = {
            phase: {'polls': 0, 'frames': 0, 'capture_seconds': 0.0}
            for phase in ('boot', 'ready')
        }
        self.assist_navi_start = assist_navi_start
        self.assist_touch_calibration = assist_touch_calibration
        self.auto_calibrate = auto_calibrate
        self.calibration_points = set()
        self.wait_for_navigation = display_mode == 2
        self.navigation_ready = False
        self.menu_sent = None
        self.menu_slow = False

    def service_menu_button(self, now):
        if self.menu_sent is not None:
            sent, offset = self.menu_sent
            if self.uart.output.find(NAVIGATION_MENU_ACK, offset) != -1:
                self.menu_sent = None
                self.messages.put(('menu', '순정 내비가 F2 입력을 처리함'))
            elif not self.menu_slow and now - sent >= 30:
                self.menu_slow = True
                self.messages.put(('menu', 'F2 전송 완료 · 순정 내비 응답이 늦음'))
        if (self.menu_sent is None or self.menu_slow) and self.navigation_ready and self.menu_button.is_set():
            self.menu_button.clear()
            self.menu_sent = (now, len(self.uart.output))
            self.menu_slow = False
            self.micom.request_display('navigation')
            self.micom.reply(NAVIGATION_MENU_PACKET)
            self.messages.put(('menu', 'F2 전송 완료 · 순정 내비 응답 확인 중'))

    def service_panel(self):
        if self.controls is None:
            return False
        try:
            button = self.controls.get_nowait()
        except Empty:
            return False
        if isinstance(button, tuple):
            name, pressed = button
            if name == 'gps' and self.gnss is not None:
                enabled, fix = pressed
                self.gnss.update(self.gps_uart, enabled, fix)
                label = '연결' if enabled else '분리'
                self.messages.put(('menu', f'가상 {self.gps_protocol.upper()} {label} · COM2'))
            elif name == 'bluetooth' and self.bluetooth is not None:
                self.bluetooth.configure(pressed)
                self.messages.put(('bluetooth', self.bluetooth.state))
            elif name == 'beep':
                self.micom.set_beep_enabled(pressed)
            elif name == 'stock-media-mute':
                self.micom.set_media_muted(pressed)
            elif name == 'stock-media-volume':
                self.micom.set_media_volume(pressed)
            elif name == 'camera-input' and self.rear_camera is not None:
                self.rear_camera.decoder.signal = pressed
            elif name == 'dmb-input' and self.dmb is not None:
                for tuner in self.dmb.values():
                    tuner.configure(pressed)
            elif name == 'radio-band' and self.radio is not None:
                self.radio.select(pressed)
                self.micom.panel_source('radio', True)
                self.micom.panel_source('radio', False)
                self.micom.reply(self.radio.status_packet())
            elif name == 'radio-seek' and self.radio is not None:
                self.radio.tune(pressed, seek=True)
                self.micom.reply(self.radio.status_packet())
            elif name == 'radio-audio' and self.radio is not None:
                self.radio.monitor = pressed
            elif name == 'reverse':
                self.micom.report_rear_view(pressed)
                if self.vehicle_sensors is not None:
                    self.vehicle_sensors.set_reverse(pressed)
                mode = '후진 활성' if pressed else '후진 해제'
                self.messages.put(('menu', f'{mode} · MICOM 후방 신호 전송'))
            elif self.micom.panel_source(name, pressed):
                self.messages.put(('menu', f'{STOCK_SOURCE_LABELS[name]} · MICOM 모드 전송'))
        elif button == 'usb' and self.phone_port is not None:
            if self.projection is None or not self.projection.running:
                self.phone_port.reconnect()
        elif button in VOLUME_STEPS:
            level = self.micom.set_navigation_volume(self.micom.navigation_volume + VOLUME_STEPS[button])
            self.messages.put(('menu', f'내비 볼륨 {level}/18 · MICOM 입력 전송'))
        elif button in NAVIGATION_KEYS:
            packet, name = NAVIGATION_KEYS[button]
            self.micom.request_display('navigation')
            self.micom.reply(packet)
            self.messages.put(('menu', f'{name} · MICOM 입력 전송'))
        elif button in ('clock_short', 'clock_held'):
            self.micom.panel_clock(held=button == 'clock_held')
            self.messages.put(('menu', 'CLOCK · MICOM 입력 전송'))
        return True

    def recover_usb_link(self, reason):
        """Re-arm the existing virtual cable after a bounded USB failure."""
        if self.phone_port is None:
            return
        projection = getattr(self, 'projection', None)
        stop = getattr(projection, 'stop', None)
        if hasattr(stop, 'is_set') and stop.is_set():
            return
        if self.usb_recovery_attempts >= USB_RECOVERY_LIMIT:
            self.messages.put(('usb', 'USB 자동 재연결 시도 횟수 초과 · 휴대폰 연결/권한을 확인하세요'))
            return
        self.usb_recovery_attempts += 1
        self.messages.put(('usb', f'{reason} · 게스트 USB 재시작 {self.usb_recovery_attempts}/{USB_RECOVERY_LIMIT}'))
        self.phone_port.reconnect()

    def service_usb_test(self):
        if self.phone_port is None or len(self.uart.output) <= self.usb_test_offset:
            return
        for event in USB_TEST_EVENT.finditer(self.uart.output, self.usb_test_offset):
            self.usb_test_offset = event.end()
            marker = event.group()
            if marker == PROJECTION_RELEASED:
                self.recover_usb_link('투사 세션 비정상 종료')
                continue
            if marker == USB_SESSION_READY:
                self.usb_recovery_attempts = 0
            if self.projection is not None and self.projection.running:
                continue
            if marker == USB_TEST_READY:
                self.usb_auth_status = None
                self.use_usb_clock()
                self.phone_port.reconnect()
            elif marker == USB_TEST_FAILURE:
                self.messages.put(('usb', 'Android Auto 연결 실패 · 휴대폰과 USB 연결을 확인하세요'))
                self.recover_usb_link('AAP 버전 협상 실패')
            elif marker in USB_AUTH_STATUS:
                self.usb_auth_status = USB_AUTH_STATUS[marker]
                self.messages.put(('usb', self.usb_auth_status))
            elif self.projection is not None:
                claimed = self.phone_port.take_projection_link()
                if claimed is not None:
                    self.projection.start(claimed)
            else:
                self.boot_timings.setdefault('android_auto_version', round(monotonic() - self.boot_started, 3))
                self.messages.put(('usb', self.usb_auth_status or 'CE Android Auto 버전 교환 완료'))
        self.usb_test_offset = max(self.usb_test_offset, len(self.uart.output) - USB_TEST_TAIL)

    def use_usb_clock(self):
        rate = getattr(self, 'usb_clock_units', None)
        if rate:
            # Rebase CPU units so the WinCE timer does not jump when the rate changes.
            ticks = self.clock_ticks()
            emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND = rate
            self.clock_units = (ticks * rate + TIMER_HZ - 1) // TIMER_HZ
            self.sync_native_gptimer(rate)
            self.next_poll_units = self.irq_poll_at = self.clock_units
            self.usb_clock_units = None

    def start_navigation(self):
        if not self.assist_navi_start:
            return
        # A prepared DiskA3 reuses the saved .061 calibration without running the wizard.
        log = self.uart.output
        # Prepared settings and the stock wizard save different record lengths.
        saved_calibration = (b'Run Touch_Calib.EXE' not in log and
                             any(file_size in log and points_size in log for file_size, points_size in (
                                 (b'Calib Sysinit FileSize = 82', b'Calib Sysinit BuffLen = 78'),
                                 (b'Calib Sysinit FileSize = 84', b'Calib Sysinit BuffLen = 80'))))
        if (b'Complete register process -- PATH_Av' not in log or
                (b'Calib file write BuffLen' not in log and not saved_calibration)):
            return
        self.assist_navi_start = False
        site = 0x16708

        def route_once(cpu, address, _size, _data):
            if instruction(cpu, address) != 0xe3540000:
                return
            if tuple(cpu.reg_read(RM[n]) for n in (4, 8, 6, 7)) != (0, 0xe0, 4, 2):
                return
            # The bench lacks the companion app event. Route only this matching decoded event.
            cpu.reg_write(RM[4], 1)
            cpu.hook_del(hook)
            self.output.with_suffix('.mode.log').write_text(
                f'{self.clock_ticks()} Assisted .061 NAVI start at {address:#x}\n', encoding='utf-8')

        hook = self.cpu.hook_add(UC_HOOK_CODE, route_once, begin=site, end=site)
        self.cpu.ctl_flush_tb()
        self.micom.reply(NAVIGATION_START_PACKET)

    def correct_touch_coordinates(self):
        if not self.assist_touch_calibration or b'Calib file write BuffLen' not in self.uart.output:
            return
        self.assist_touch_calibration = False
        read_point, set_points = 0xc0841368, 0xc084186c
        registers = (*RM, UC_ARM_REG_CPSR)
        saved = None

        def calibrate(cpu, address, _size, _data):
            nonlocal saved
            if instruction(cpu, address) != 0xeb0007f8 or instruction(cpu, set_points) != 0xe92d4ff0:
                return
            if saved is not None:
                if cpu.reg_read(RM[-1]) != read_point:
                    return
                physical, scratch, values = saved
                result = cpu.reg_read(RM[0])
                cpu.mem_write(physical, scratch)
                for reg, value in zip(registers, values):
                    cpu.reg_write(reg, value)
                cpu.hook_del(hook)
                self.output.with_suffix('.recalibration.log').write_text(
                    f'{self.clock_ticks()} Native GD13MY touch calibration result {result}\n', encoding='utf-8')
                return
            stack = (cpu.reg_read(RM[-2]) - 96) & ~7
            args, reserve = translate(cpu, stack), translate(cpu, stack - 0x280)
            last = translate(cpu, stack + 87)
            if not (args and reserve and last and args.physical is not None and reserve.physical is not None and
                    last.physical == args.physical + 87 and
                    self.contains_ram(args.physical, 88) and self.contains_ram(reserve.physical, 0x280)):
                return
            # The desktop coordinates are already the .061 controller's raw coordinates.
            x = (400, 160, 160, 640, 640)
            y = (240, 96, 384, 384, 96)
            saved = (args.physical, bytes(cpu.mem_read(args.physical, 88)),
                     [cpu.reg_read(reg) for reg in registers])
            cpu.mem_write(args.physical, struct.pack('<22I', stack + 68, 0, *x, *y, *x, *y))
            for reg, value in zip(RM, (5, stack + 8, stack + 28, stack + 48)):
                cpu.reg_write(reg, value)
            cpu.reg_write(RM[-2], stack)
            cpu.reg_write(RM[-1], read_point)
            cpu.reg_write(UC_ARM_REG_PC, set_points)

        hook = self.cpu.hook_add(UC_HOOK_CODE, calibrate, begin=read_point, end=read_point)
        self.cpu.ctl_flush_tb()

    def attach_host_vid1(self, backend):
        import av
        from gd13my_guest_vid1 import GuestVid1

        self.guest_vid1 = GuestVid1(self, av, backend)
        self.next_vid1_scan = 0

    def poll_devices(self, cpu):
        if self.clock_units < self.next_poll_units:
            return
        self.next_poll_units = self.clock_units + min(131_072, emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND // 125)
        if self.closing.is_set():
            cpu.emu_stop()
            return
        ticks = self.clock_ticks()
        if (self.guest_vid1 is not None and not self.guest_vid1.hooks and self.guest_vid1.scans < 3
                and ticks >= self.next_vid1_scan):
            self.next_vid1_scan = ticks + 8 * TIMER_HZ
            if b'DSP Version FAILED' in self.uart.output:
                self.guest_vid1.discover()
                if self.guest_vid1.hooks:
                    self.messages.put(('vid1', 'WinCE VID1 연결 · H.264 호출 대기'))
        if self.dma is not None and self.dma.playback_clock is not None:
            self.dma.service_playback(ticks)
        if self.gnss is not None:
            self.gnss.service(self.gps_uart, ticks, TIMER_HZ)
            self.vehicle_sensors.service(ticks, TIMER_HZ, self.gnss.fix.speed)
        if self.bluetooth is not None:
            previous = self.bluetooth.state
            self.bluetooth.service(ticks, TIMER_HZ)
            if previous != self.bluetooth.state:
                self.messages.put(('bluetooth', self.bluetooth.state))
        if self.rear_camera is not None:
            self.rear_camera.service(self.contains_ram, cpu.mem_write)
        if self.radio is not None and self.radio_ui_revision != self.radio.revision:
            self.radio_ui_revision = self.radio.revision
            self.messages.put(('radio', self.radio.report()))
        if self.dmb is not None:
            for tuner in self.dmb.values():
                tuner.service(ticks, TIMER_HZ)
            if self.dma is not None:
                self.dma.service_dmb()
        if self.touch.pending is None and ticks >= self.next_touch_tick:
            try:
                sample = self.pointer.get_nowait()
            except Empty:
                sample = self.held_contact
            if sample is not None:
                self.submit_input(sample, ticks)
        now = monotonic()
        self.observe_lcd_blit(now)
        self.service_panel()
        self.service_radio_audio(now)
        if self.phone_port is not None:
            self.phone_port.poll()
        if self.menu_button.is_set() or self.menu_sent is not None:
            self.service_menu_button(now)
        if now >= self.next_serial_time:
            self.next_serial_time = now + 1
            if self.vehicle_sensors is not None:
                self.messages.put(('vehicle_sensors', self.vehicle_sensors.report()))
                if self.gps_protocol == 'gnb':
                    self.messages.put(('gnb_status', self.gnss.transmitted))
            if self.dmb is not None:
                tuner = self.dmb[0x40]
                transfers = self.dma.dmb_transfers if self.dma is not None else 0
                self.messages.put(('dmb', (tuner.present, tuner.locked, tuner.streaming, transfers)))
            self.service_usb_test()
            self.correct_touch_coordinates()
            self.start_navigation()
            if not self.navigation_ready and self.has_navigation():
                self.navigation_ready = True
                self.ready_ticks = ticks
                self.boot_timings['navigation_ready'] = round(now - self.boot_started, 3)
                if self.wait_for_navigation:
                    self.micom.report_rear_view()
                if self.projection is not None:
                    self.projection.ready.set()
                self.messages.put(('navigation_ready', None))
            self.messages.put(('heartbeat', (ticks // TIMER_HZ, self.touch.consumed)))
            if self.sample_performance and self.navigation_ready:
                self.messages.put(('performance', {
                    'clock_ticks': ticks, 'block_clock_units': self.clock_units,
                    'irqs': sum(self.irq_counts.values()), 'timer_irqs': self.irq_counts[37],
                    'lcd_polls': self.lcd_stats['ready']['polls'],
                    'lcd_frames': self.lcd_stats['ready']['frames'],
                    'lcd_capture_seconds': self.lcd_stats['ready']['capture_seconds'],
                    'map_swaps': self.stock_renderer.ready_swaps if self.stock_renderer else 0,
                    'map_copy_seconds': self.stock_renderer.map_copy_seconds if self.stock_renderer else 0,
                }))
            self.flush_serial()
        if self.display.active is not None and now >= self.next_frame_time:
            self.publish_frame()

    def has_navigation(self):
        if not self.wait_for_navigation:
            return self.last_frame is not None
        serial = self.uart.output
        # Selecting AV while the consent screen is visible changes the later
        # navigation acknowledgement from the startup case to a mode return.
        consent = serial.find(NAVIGATION_AGREED)
        return (NAVIGATION_READY in serial or
                consent >= 0 and NAVIGATION_RETURN_READY.search(serial, consent + len(NAVIGATION_AGREED)) is not None)

    def submit_input(self, sample, ticks):
        if sample == NAVIGATION_MENU_PACKET:
            self.micom.reply(NAVIGATION_MENU_PACKET)
            return
        self.touch.submit(*sample)
        self.held_contact = sample if sample[2] else None
        self.next_touch_tick = ticks + TOUCH_SAMPLE_TICKS

    def service_radio_audio(self, now):
        if self.radio is None or self.audio_output is None:
            return
        station = self.radio.monitored_station
        if station != self.radio_station:
            self.audio_output.change_virtual_radio(station is not None)
            self.radio_station = station
        block = self.radio.audio_block(station, now)
        if block is not None:
            self.audio_output.push_virtual_radio(block)
        if station is not None:
            return self.radio.next_audio

    def stock_media_changed(self, muted, level):
        self.audio_output.set_stock_media(muted, level)
        self.messages.put(('stock_media', (muted, level)))

    def run_window(self, seconds):
        deadline = monotonic() + seconds
        while True:
            report = self.run(instructions=0, seconds=max(1, ceil(deadline - monotonic())))
            if self.closing.is_set():
                if report['stop'] != 'guest_error':
                    report['stop'] = 'guest_stopped'
            else:
                self.service_usb_test()
            self.flush_serial()
            self.publish_frame()
            if report['stop'] != 'guest_idle':
                return report

            self.messages.put(('idle', None))
            while not self.closing.is_set() and monotonic() < deadline:
                now = monotonic()
                radio_deadline = self.service_radio_audio(now)
                # The tuner and its audio output keep running while the CE CPU waits.
                timeout = 0.1 if radio_deadline is None else min(0.1, radio_deadline - now)
                try:
                    sample = self.pointer.get(timeout=timeout)
                except Empty:
                    if self.navigation_ready and self.menu_button.is_set():
                        self.service_menu_button(monotonic())
                    elif not self.service_panel() and (self.phone_port is None or not self.phone_port.poll()):
                        continue
                else:
                    self.submit_input(sample, self.clock_ticks())
                self.entry = self.cpu.reg_read(UC_ARM_REG_PC) | ((self.cpu.reg_read(UC_ARM_REG_CPSR) >> 5) & 1)
                self.idle_blocked = False
                self.power.wake()
                self.messages.put(('resumed', None))
                break
            else:
                if self.closing.is_set() and report['stop'] != 'guest_error':
                    report['stop'] = 'guest_stopped'
                return report

    def flush_serial(self):
        if len(self.uart.output) != self.serial_length:
            with self.output.with_suffix('.serial.log').open('ab') as serial:
                serial.write(self.uart.output[self.serial_length:])
            self.serial_length = len(self.uart.output)
        diagnostic = self.uart.drain_diagnostics()
        diagnostic_path = self.output.with_suffix('.android-auto.log')
        if diagnostic:
            append_rotating_log(diagnostic_path, diagnostic)
        truncated = getattr(self.uart, 'truncated_bytes', 0)
        if truncated > self.serial_truncated_seen:
            append_rotating_log(
                diagnostic_path,
                (f'I30_AA_DIAG host.serial_trace_cap limit={self.uart.trace_limit} '
                 f'total={self.uart.total_bytes} dropped={truncated}\r\n').encode('ascii'))
            self.serial_truncated_seen = truncated
        dropped = getattr(self.uart, 'diagnostic_dropped_bytes', 0)
        if dropped > self.diagnostic_dropped_seen:
            append_rotating_log(
                diagnostic_path,
                (f'I30_AA_DIAG host.android_auto_log_buffer_cap '
                 f'limit={self.uart.diagnostic_limit} dropped={dropped}\r\n').encode('ascii'))
            self.diagnostic_dropped_seen = dropped

    def observe_lcd_blit(self, started):
        serial = self.uart.output
        if len(serial) == self.lcd_blit_serial_length:
            return
        self.lcd_blit_serial_length = len(serial)
        for marker in LCD_BLIT_EVENT.finditer(serial, self.lcd_blit_offset):
            self.lcd_blit_active = marker[1] == b'begin'
            if self.lcd_blit_active:
                self.lcd_blit_started = started
            elif self.lcd_blit_started is not None:
                self.lcd_blits['completed'] += 1
                self.lcd_blits['sampled_wall_seconds'] += started - self.lcd_blit_started
                completed_at = started - self.boot_started
                self.lcd_blits.setdefault('first_completion', completed_at)
                self.lcd_blits['last_completion'] = completed_at
                self.lcd_blit_started = None
                self.next_frame_time = min(self.next_frame_time, started)
            self.lcd_blit_offset = marker.end()
        self.lcd_blit_offset = max(self.lcd_blit_offset, len(serial) - 24)

    def publish_frame(self):
        started = monotonic()
        self.observe_lcd_blit(started)
        if self.lcd_blit_active and len(self.uart.output) < self.uart.trace_limit:
            self.lcd_blits['deferred_polls'] += 1
            self.next_frame_time = started + self.frame_poll_interval
            return
        report, frame = self.display.capture_rgb(self.cpu.mem_read, self.contains_ram)
        capture_seconds = monotonic() - started
        stats = self.lcd_stats['ready' if self.navigation_ready else 'boot']
        stats['polls'] += 1
        stats['capture_seconds'] += capture_seconds
        # Poll unchanged screens quickly and leave CPU time for the guest during animations.
        self.next_frame_time = started + max(self.frame_poll_interval, 4 * capture_seconds)
        if frame is None:
            return
        if self.last_frame is None and report['uniform']:
            return
        if self.auto_calibrate and b'Run Touch_Calib.EXE' in self.uart.output:
            if b'Calib file write BuffLen' in self.uart.output:
                self.auto_calibrate = False
            else:
                contact = self.display.calibration_contact(self.calibration_points)
                if contact is not None:
                    self.calibration_points.add(contact)
                    self.auto_calibrate = contact != (400, 230)
                    for _ in range(34):
                        self.pointer.put((*contact, True))
                    self.pointer.put((*contact, False))
        if frame == self.last_frame:
            return
        self.boot_timings.setdefault('first_lcd_frame', round(started - self.boot_started, 3))
        self.last_frame = frame
        self.last_frame_size = report['width'], report['height']
        stats['frames'] += 1
        self.messages.put(('frame', (frame, started)))
        if self.live_png:
            self.save_lcd_snapshot()

    def save_lcd_snapshot(self):
        if self.last_frame is not None:
            from gd13my_display import scanout_png

            self.output.with_suffix('.png').write_bytes(scanout_png(*self.last_frame_size, self.last_frame))

def boot(image, disk, seconds, messages, pointer, menu_button, closing, output, public_rom, display_mode,
         software_gl_app, assist_navi_start, assist_touch_calibration, app_volume, usb_port, libusb, panel,
         state_path=None, usb_on_test=False, projection=None, auto_calibrate=False,
         boot_trace=False, show_map_preview=False, host_utc_offset=None, boot_clock_units=None, usb_clock_units=None,
         live_png=False, sample_performance=False, guest_audio_settings=None, host_filetime=False,
         host_gl_backend=None, guest_rtc=False, virtual_gps=False, virtual_bluetooth=False, vid1_host_backend=None,
         virtual_camera=False, gps_pulses_per_km=4000, virtual_radio=False, virtual_dmb=False, dmb_transport=b'',
         gps_protocol='nmea', dmb_connected=True, stock_phone_event_guard=False):
    phone_port = None
    try:
        if boot_clock_units is not None:
            emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND = boot_clock_units
        if usb_port:
            from gd13my_usb_pc import PhonePort

            def usb_trace(text):
                with output.with_suffix('.usb-host.log').open('a', encoding='utf-8') as log:
                    print(text, file=log)

            def usb_status(text):
                usb_trace(text)
                messages.put(('usb', text))

            try:
                phone_port = PhonePort(usb_port, libusb, usb_status, usb_trace, wait_for_test=usb_on_test)
            except (ImportError, ValueError) as error:
                if usb_port != 'auto':
                    raise
                usb_status(f'USB 자동 연결 사용 불가 · {error}')
        bluetooth_radios = None
        if virtual_bluetooth:
            from gd13my_bluetooth import host_radio_status

            try:
                bluetooth_radios = host_radio_status()
                if bluetooth_radios is not None:
                    messages.put(('bluetooth_host', f'Windows 어댑터 {len(bluetooth_radios)}개 · PC 연결 대기'))
            except OSError as error:
                messages.put(('bluetooth_host', f'Windows 어댑터 조회 오류 {error.winerror}'))
        with disk.open('rb') as media, (app_volume.open('rb') if app_volume else nullcontext()) as app:
            end = DISK_START_LBA + fstat(media.fileno()).st_size // ReadOnlyHsMmc.SECTOR
            backing = AppPartitionOverlay(media, app) if app is not None else media
            card = ReadOnlyHsMmc(backing, first_lba=DISK_START_LBA, writable_lbas=(DISK_START_LBA, end))
            state = persistent_diska(state_path, card) if state_path is not None else nullcontext()
            with state as restored:
                rtc = rtc_path = None
                if guest_rtc:
                    from gd13my_rtc import EpsonRtc

                    rtc_path = state_path.with_suffix('.rtc.json') if state_path is not None else None
                    offset = json.loads(rtc_path.read_text(encoding='utf-8')) if rtc_path and rtc_path.is_file() else 0
                    if not isinstance(offset, int) or not -100 * 366 * 86400 <= offset <= 100 * 366 * 86400:
                        raise ValueError('Invalid saved guest RTC offset')
                    rtc = EpsonRtc(offset=offset)
                # The changing mailbox bytes are outside the persistent image identity.
                if host_utc_offset is not None:
                    backing.enable_host_utc(host_utc_offset)
                run = WindowedRun(image.read_bytes(), card,
                                  messages, pointer, menu_button, closing, output,
                                  omap_public_rom=public_rom.read_bytes() if public_rom else None,
                                  display_mode=display_mode, assist_navi_start=assist_navi_start,
                                  assist_touch_calibration=assist_touch_calibration, phone_port=phone_port,
                                  controls=panel, projection=projection, auto_calibrate=auto_calibrate,
                                  boot_trace=boot_trace, usb_clock_units=usb_clock_units, live_png=live_png,
                                  rtc=rtc, virtual_gps=virtual_gps, virtual_bluetooth=virtual_bluetooth,
                                  virtual_camera=virtual_camera, gps_pulses_per_km=gps_pulses_per_km,
                                  virtual_radio=virtual_radio, virtual_dmb=virtual_dmb,
                                  dmb_transport=dmb_transport, gps_protocol=gps_protocol,
                                  dmb_connected=dmb_connected)
                rejected_phone_events = None
                if stock_phone_event_guard:
                    from gd13my_guest_phone_guard import install_phone_event_guard

                    rejected_phone_events = install_phone_event_guard(run)
                if host_filetime:
                    from gd13my_guest_clock import install_test_filetime

                    install_test_filetime(run)
                if vid1_host_backend:
                    try:
                        run.attach_host_vid1(vid1_host_backend)
                    except ImportError as error:
                        messages.put(('vid1', f'VID1 호스트 디코드 사용 불가 · {error}'))
                renderer = None
                run.sample_performance = sample_performance
                if software_gl_app is not None:
                    from gd13my_software_gl import GuestGL

                    renderer = GuestGL(run, software_gl_app, preview=show_map_preview, backend=host_gl_backend)
                    run.stock_renderer = renderer
                guest_audio = None
                try:
                    if guest_audio_settings is not None:
                        from gd13my_guest_audio import GuestAudioOutput, PcmCapture
                        from i30_receiver.audio_win import WavePlayback

                        sink = (PcmCapture(output.with_suffix('.guest-pcm.wav')) if guest_audio_settings.capture_only
                                else WavePlayback())
                        candidate = GuestAudioOutput(sink, guest_audio_settings,
                                                     output.with_suffix('.guest-audio.json'),
                                                     lambda status: messages.put(('guest_audio', status)))
                        try:
                            candidate.attach(run, TIMER_HZ)
                        except (OSError, ValueError) as error:
                            messages.put(('guest_audio', f'게스트 오디오 사용 불가 · {error}'))
                        else:
                            candidate.start()
                            guest_audio = candidate
                            run.audio_output = guest_audio
                            run.micom.media_changed = run.stock_media_changed
                            run.micom.beep_trigger = guest_audio.play_micom_effect
                    report = run.run_window(seconds)
                finally:
                    if run.guest_vid1 is not None:
                        run.guest_vid1.close()
                    try:
                        if phone_port is not None:
                            port, phone_port = phone_port, None
                            port.shutdown()
                    finally:
                        try:
                            if guest_audio is not None:
                                guest_audio.close()
                        finally:
                            if renderer is not None:
                                renderer.close()
                report['touch'] = {'samples': run.touch.consumed, 'last_reply': hex(run.touch.last_reply),
                                   'commands': {hex(word): count for word, count in run.touch.commands.items()}}
                report['wall_seconds_from_guest_init'] = run.boot_timings
                report['lcd_capture'] = run.lcd_stats
                report['lcd_blits'] = run.lcd_blits
                report['ready_clock_ticks'] = run.ready_ticks
                if not live_png:
                    run.save_lcd_snapshot()
                if renderer is not None:
                    report['stock_map'] = renderer.map_report()
                report['virtual_micom_requests'] = list(run.micom.exchanges)
                report['virtual_micom_beep'] = {'enabled': run.micom.beep_enabled,
                                               'requests': run.micom.beep_requests,
                                               'commands': dict(run.micom.beep_commands)}
                if rtc is not None:
                    report['guest_rtc'] = {'reads': rtc.read_count, 'writes': rtc.write_count, 'offset': rtc.offset}
                    if rtc_path is not None and report['stop'] != 'guest_error':
                        staging = rtc_path.with_suffix('.tmp')
                        staging.write_text(json.dumps(rtc.offset), encoding='utf-8')
                        staging.replace(rtc_path)
                if run.gnss is not None:
                    report['virtual_gps'] = {'protocol': gps_protocol, 'sentences': run.gnss.transmitted,
                                             'enabled': run.gnss.enabled,
                                             'guest_tx_first_bytes': run.gps_uart.output[:64].hex(),
                                             'rx_pending_bytes': len(run.gps_uart.input)}
                    if gps_protocol == 'gnb':
                        report['virtual_gps']['receiver_state'] = run.gnss.state
                    else:
                        report['virtual_gps']['nmea_sentences'] = run.gnss.transmitted
                    report['vehicle_sensors'] = run.vehicle_sensors.report()
                if rejected_phone_events is not None:
                    report['stock_phone_null_events'] = dict(rejected_phone_events)
                if run.bluetooth is not None:
                    report['virtual_bluetooth'] = run.bluetooth.status()
                    if bluetooth_radios is not None:
                        report['host_bluetooth_radios'] = bluetooth_radios
                if run.guest_vid1 is not None:
                    report['guest_vid1'] = run.guest_vid1.report()
                if run.rear_camera is not None:
                    report['virtual_camera'] = run.rear_camera.report()
                if run.radio is not None:
                    report['virtual_radio'] = run.radio.report()
                if run.dmb is not None:
                    report['virtual_dmb'] = {hex(address): tuner.status() for address, tuner in run.dmb.items()}
                    if run.dma is not None:
                        report['dmb_dma_transfers'] = run.dma.dmb_transfers
                report['media']['overlay_sectors'] = len(card.overlay)
                if restored is not None:
                    report['media']['restored_diska_sectors'] = restored
                    if report['stop'] == 'guest_error':
                        card.overlay.clear()
        output.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        messages.put(('stopped', report['stop']))
    except (ImportError, OSError, ValueError) as error:
        messages.put(('error', str(error)))
    finally:
        try:
            if phone_port is not None:
                phone_port.shutdown()
        finally:
            if projection is not None:
                projection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, default=ROM_PATH)
    parser.add_argument('--disk', type=Path, default=BOOT_DIR / 'diska.img')
    parser.add_argument('--output-dir', type=Path, default=BOOT_DIR, help='Directory for emulator screenshots and logs')
    parser.add_argument('--boot-trace', action='store_true', help='Record detailed WinCE API calls for boot diagnosis')
    parser.add_argument('--app-volume', type=Path, help='Use DiskA from a compact image while retaining the original map volumes')
    parser.add_argument('--host-utc-offset', type=int, help='Supply current UTC to the reserved DiskA mailbox')
    parser.add_argument('--host-filetime', action='store_true',
                        help='Supply current host UTC through the WinCE FILETIME API for emulator tests')
    parser.add_argument('--guest-rtc', action='store_true', help='Attach the virtual Epson calendar on WinCE I2C2')
    parser.add_argument('--virtual-gps', action='store_true', help='Attach the editable virtual NMEA receiver on COM2')
    parser.add_argument('--gps-protocol', choices=('nmea', 'gnb'), default='nmea',
                        help='Choose diagnostic NMEA or the experimental native GNB startup model')
    parser.add_argument('--gps-pulses-per-km', type=int, default=4000,
                        help='Bench calibration for the virtual GPS1 vehicle-speed input')
    parser.add_argument('--virtual-bluetooth', action='store_true',
                        help='Attach the virtual COM4 Bluetooth control link without a host radio')
    parser.add_argument('--vid1-host-backend', choices=('off', 'software', 'd3d11va', 'dxva2'),
                        help='Expose experimental host H.264 decoding at the emulator VID1 boundary')
    parser.add_argument('--virtual-camera', action='store_true',
                        help='Supply a virtual countdown source to the stock rear-camera driver')
    parser.add_argument('--virtual-radio', action='store_true',
                        help='Attach a virtual FM/AM tuner with MICOM status and tuning')
    parser.add_argument('--virtual-dmb', action='store_true', help='Attach the synthetic INC T-DMB ensemble')
    parser.add_argument('--dmb-connected-at-boot', action='store_true',
                        help='Connect the virtual tuner before WinCE probes the hardware')
    parser.add_argument('--guard-stock-phone-null-event', action='store_true',
                        help='Ignore a verified stock phone UI null event in this PC session')
    parser.add_argument('--dmb-ts', type=Path, help='Send a 188-byte-packet countdown MPEG-TS through the virtual tuner')
    parser.add_argument('--save-state', type=Path, help='Keep guest DiskA and DiskA3 writes in a separate state database')
    parser.add_argument('--live-png', action='store_true', help='Write each changed LCD frame as a diagnostic PNG')
    parser.add_argument('--usb-port', metavar='BUS-PORT|auto',
                        help='Forward a physical port, or select a single eligible phone after the guest requests it')
    parser.add_argument('--usb-on-test', action='store_true', help='Attach the selected USB port when the CE test starts')
    projection_mode = parser.add_mutually_exclusive_group()
    projection_mode.add_argument('--projection-ca', type=Path, help='Enable phone projection with this enrolled CA')
    projection_mode.add_argument('--projection-mock', action='store_true', help='Use a local synthetic projection peer')
    parser.add_argument('--projection-decode', choices=('software', 'd3d11va', 'dxva2'), default='software',
                        help='Choose H.264 decoding for the host-owned projection surface')
    projection_peer = parser.add_mutually_exclusive_group()
    projection_peer.add_argument('--projection-peer-name')
    projection_peer.add_argument('--projection-peer-sha256')
    parser.add_argument('--projection-cert', type=Path, help='Enrolled receiver client certificate')
    parser.add_argument('--projection-key', type=Path, help='Enrolled receiver client key')
    parser.add_argument('--projection-audio-out', type=int, help='WinMM device index for projected audio')
    parser.add_argument('--no-guest-audio', action='store_true', help='Do not send WinCE PCM to the Windows speaker')
    parser.add_argument('--guest-audio-source', choices=('wave', 'dma'), default='wave',
                        help='Use accepted WaveOut buffers or actual McBSP playback DMA data')
    parser.add_argument('--guest-pcm-capture', action='store_true',
                        help='Capture up to 120 seconds of guest playback to WAV with the speaker off')
    parser.add_argument('--guest-volume', type=int, choices=range(101), metavar='0–100', default=65,
                        help='Set the initial guest playback volume percentage')
    parser.add_argument('--host-gl-backend', choices=('auto', 'software'),
                        help='Use hardware WGL when available or explicitly use software OpenGL')
    parser.add_argument('--projection-mic-in', type=int, help='WinMM device index for the optional projection microphone')
    parser.add_argument('--libusb', type=Path, help='Optional libusb DLL path for the physical USB port')
    parser.add_argument('--omap-public-rom', type=Path, help='32 KiB OMAP35x public ROM at physical 0x40014000')
    parser.add_argument('--micom-display', choices=('av', 'navi'), default='av',
                        help='Initial display mode reported by the virtual MICOM')
    parser.add_argument('--assist-navi-start', action='store_true',
                        help='Replay the missing initial application-mode event on the .061 bench')
    parser.add_argument('--assist-touch-calibration', action='store_true',
                        help='Align simulated touch coordinates after stock .061 calibration')
    parser.add_argument('--auto-calibrate', action='store_true',
                        help='Replay the five recognized .061 calibration targets for the virtual touchscreen')
    parser.add_argument('--guest-clock-mhz', type=float, default=64,
                        help='Emulated CPU units per second in millions (default: 64)')
    parser.add_argument('--usb-clock-mhz', type=float, help='Guest CPU rate after native USB testing starts')
    parser.add_argument('--software-gl-app', type=Path,
                        help='Optional software renderer for the extracted stock GDdNavi.exe')
    parser.add_argument('--show-map-preview', action='store_true',
                        help='Open a separate map-only debugging window')
    parser.add_argument('--seconds', type=int, default=900)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error('--seconds must be positive')
    if not 1 <= args.gps_pulses_per_km <= 20000:
        parser.error('--gps-pulses-per-km must be between 1 and 20000')
    if args.gps_protocol == 'gnb' and not args.virtual_gps:
        parser.error('--gps-protocol gnb requires --virtual-gps')
    if args.dmb_connected_at_boot and not args.virtual_dmb:
        parser.error('--dmb-connected-at-boot requires --virtual-dmb')
    dmb_transport = b''
    if args.dmb_ts:
        if not args.virtual_dmb:
            parser.error('--dmb-ts requires --virtual-dmb')
        try:
            with args.dmb_ts.open('rb') as source:
                dmb_transport = source.read(8 * 1024 * 1024 + 1)
            if not 0 < len(dmb_transport) <= 8 * 1024 * 1024:
                raise ValueError('The DMB transport must contain between 1 byte and 8 MiB')
        except (OSError, ValueError) as error:
            parser.error(str(error))
    if args.host_utc_offset is not None and args.app_volume is None:
        parser.error('--host-utc-offset requires --app-volume')
    clock_units = args.guest_clock_mhz * 1_000_000
    if not isfinite(clock_units) or clock_units < 1:
        parser.error('--guest-clock-mhz must specify a finite rate of at least one CPU unit per second')
    usb_clock_units = None
    if args.usb_clock_mhz is not None:
        if not 1 <= args.usb_clock_mhz <= 100:
            parser.error('--usb-clock-mhz must be between 1 and 100')
        usb_clock_units = round(args.usb_clock_mhz * 1_000_000)
    if args.assist_navi_start and args.micom_display != 'navi':
        parser.error('--assist-navi-start requires --micom-display navi')
    if args.usb_on_test and not args.usb_port:
        parser.error('--usb-on-test requires --usb-port')
    if (args.projection_ca or args.projection_mock) and args.micom_display != 'navi':
        parser.error('Projection requires --micom-display navi')
    if args.projection_ca and not args.usb_on_test:
        parser.error('Live projection requires --usb-port and --usb-on-test')
    if args.projection_mock and args.usb_port:
        parser.error('Mock projection does not take a physical USB port')
    if args.usb_port and not args.guest_rtc:
        # Physical Android Auto validates certificate time even on a fresh DiskA.
        args.host_filetime = True
    if args.projection_ca is None and any(option is not None for option in
                                         (args.projection_peer_name, args.projection_peer_sha256,
                                          args.projection_cert, args.projection_key,
                                          args.projection_audio_out, args.projection_mic_in)):
        parser.error('Projection trust and audio options require --projection-ca')
    emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND = int(clock_units)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / datetime.now().strftime('gd13my-window-%Y%m%d-%H%M%S-%f')
    messages = ViewerMessages()
    projection = None
    if args.projection_ca or args.projection_mock:
        try:
            import av
            from gd13my_projection import Projection
            from i30_receiver.cli import openssl_path, require_windows_audio
            from i30_receiver.tls import client_context

            if args.projection_mock and openssl_path() is None:
                raise ValueError('OpenSSL CLI is required for the mock certificate')
            if args.projection_audio_out is not None or args.projection_mic_in is not None:
                require_windows_audio()
            tls = (client_context(args.projection_ca, args.projection_peer_name, args.projection_peer_sha256,
                                  args.projection_cert, args.projection_key) if args.projection_ca else None)
            projection = Projection(av, messages, output, tls_factory=tls, mock=args.projection_mock,
                                    audio_out=args.projection_audio_out, mic_in=args.projection_mic_in,
                                    video_backend=args.projection_decode)
        except (ImportError, OSError, ValueError) as error:
            parser.error(str(error))

    guest_audio_settings = None
    if sys.platform == 'win32' and not args.no_guest_audio:
        from gd13my_guest_audio import GuestAudioSettings

        guest_audio_settings = GuestAudioSettings(volume=args.guest_volume / 100, source=args.guest_audio_source,
                                                 capture_only=args.guest_pcm_capture)

    root = tk.Tk()
    root.title('GD13MY 순정 펌웨어')
    root.resizable(False, False)
    canvas = tk.Canvas(root, width=800, height=480, highlightthickness=0, background='black')
    canvas.pack()
    viewport = canvas.create_image(0, 0, anchor='nw')
    status = tk.StringVar(value='순정 펌웨어 부팅 중')
    input_status = tk.StringVar(value='내비가 로딩되면 F2로 메뉴를 열 수 있습니다.')
    controls = tk.Frame(root)
    controls.pack(fill='x')
    bezel = tk.Frame(root)
    bezel.pack(fill='x', padx=8, pady=4)
    tk.Label(controls, textvariable=status, anchor='w', padx=8, pady=6).pack(side='left', fill='x', expand=True)
    tk.Label(root, textvariable=input_status, anchor='w', padx=8, pady=4).pack(fill='x')
    usb_status = tk.StringVar(value=f'물리 USB {args.usb_port} 연결 대기')
    if args.usb_port:
        tk.Label(root, textvariable=usb_status, anchor='w', padx=8, pady=4, wraplength=775).pack(fill='x')
    projection_status = tk.StringVar(value='모의 투사 대기' if args.projection_mock else 'CE USB 연결 시험 대기')
    if projection is not None:
        tk.Label(root, textvariable=projection_status, anchor='w', padx=8, pady=4, wraplength=775).pack(fill='x')
    displayed_frame = picture = stock_frame = projected_frame = None
    reverse = tk.BooleanVar(value=False)
    if args.vid1_host_backend:
        vid1_bar = tk.Frame(root)
        vid1_bar.pack(fill='x', padx=8, pady=4)
        vid1_mode = tk.StringVar(value=args.vid1_host_backend)
        vid1_status = tk.StringVar()
        tk.Label(vid1_bar, textvariable=vid1_status, anchor='w').pack(side='left')
        tk.OptionMenu(vid1_bar, vid1_mode, 'off', 'software', 'd3d11va', 'dxva2').pack(side='right')
        tk.Label(vid1_bar, text='가상 VID1 H.264 실험 · 다음 시동에 적용').pack(side='right')
    if args.software_gl_app:
        gl_bar = tk.Frame(root)
        gl_bar.pack(fill='x', padx=8, pady=4)
        gl_status = tk.StringVar(value='호스트 OpenGL 확인 중')
        gl_mode = tk.StringVar(value=args.host_gl_backend or '기존 설정')
        tk.Label(gl_bar, textvariable=gl_status, anchor='w').pack(side='left')
        tk.OptionMenu(gl_bar, gl_mode, 'auto', 'software').pack(side='right')
        tk.Label(gl_bar, text='호스트 OpenGL · 다음 시동에 적용').pack(side='right')

    gpu_usage = None
    if sys.platform == 'win32' and (args.vid1_host_backend or args.software_gl_app):
        from gd13my_gpu_usage import GpuEngineUsage

        gpu_status = tk.StringVar(value='GPU 엔진 최대 —')
        try:
            gpu_usage = GpuEngineUsage()
        except (OSError, AttributeError):
            gpu_status.set('GPU 엔진 계측 사용 불가')
        gpu_bar = vid1_bar if args.vid1_host_backend else gl_bar
        tk.Label(gpu_bar, textvariable=gpu_status).pack(side='left', padx=8)

    pointer = SimpleQueue()
    panel = SimpleQueue()
    menu_button = Event()
    closing = Event()
    display_mode = 2 if args.micom_display == 'navi' else 3
    worker = None
    window_closing = power_stopping = False
    power_error = None
    guest_visible = False
    navigation_ready = False
    pressed = None
    idle = False
    last_heartbeat = None
    guest_seconds = touches = 0
    map_view = map_picture = None
    presentation = {}
    perf_wall, perf_cpu = monotonic(), process_time()
    perf_frames, perf_submit_ms, perf_label = 0, 0.0, ''
    scanout_to_tk_ms = None
    boot_output = None
    active_gps_protocol = args.gps_protocol

    def save_presentation():
        if presentation:
            boot_output.with_suffix('.tk.json').write_text(json.dumps(presentation, indent=2), encoding='utf-8')
            presentation.clear()

    def power_on():
        nonlocal worker, closing, pointer, panel, menu_button, boot_output
        nonlocal displayed_frame, picture, stock_frame, projected_frame, guest_visible, navigation_ready, pressed
        nonlocal idle, last_heartbeat, guest_seconds, touches, map_view, map_picture, power_error
        nonlocal perf_wall, perf_cpu, perf_frames, perf_submit_ms, perf_label
        nonlocal active_gps_protocol, scanout_to_tk_ms
        if window_closing or power_stopping or (worker is not None and worker.is_alive()):
            return
        # The previous boot has released USB and committed its DiskA overlay before this starts.
        while True:
            try:
                messages.get_nowait()
            except Empty:
                break
        closing, menu_button = Event(), Event()
        pointer, panel = SimpleQueue(), SimpleQueue()
        displayed_frame = picture = stock_frame = projected_frame = pressed = None
        reverse.set(False)
        rear_control.configure(state='disabled')
        beep_control.configure(state='disabled')
        beep_enabled.set(True)
        guest_visible = navigation_ready = idle = False
        power_error = None
        perf_wall, perf_cpu = monotonic(), process_time()
        perf_frames, perf_submit_ms, perf_label = 0, 0.0, ''
        scanout_to_tk_ms = None
        host_gl_backend = None
        if args.software_gl_app:
            mode = gl_mode.get()
            host_gl_backend = mode if mode in ('auto', 'software') else None
            gl_status.set('호스트 OpenGL 확인 중')
        vid1_backend = None
        if args.vid1_host_backend:
            mode = vid1_mode.get()
            vid1_backend = None if mode == 'off' else mode
            vid1_status.set('기존 디코더 경로' if vid1_backend is None else 'WinCE VID1 드라이버 검색 중')
        last_heartbeat = None
        guest_seconds = touches = 0
        active_gps_protocol = gps_mode.get() if args.virtual_gps else args.gps_protocol
        canvas.itemconfigure(viewport, image='')
        if map_view is not None:
            map_view.destroy()
            map_view = map_picture = None
        status.set('순정 펌웨어 부팅 중')
        input_status.set('내비가 로딩되면 F2로 메뉴를 열 수 있습니다.')
        usb_status.set(f'물리 USB {args.usb_port} 연결 대기')
        boot_output = args.output_dir / datetime.now().strftime('gd13my-window-%Y%m%d-%H%M%S-%f')
        if guest_audio_settings is not None:
            audio_status.set('게스트 PCM 대기')
            stock_mute.set(False)
            stock_level.set(15)
        presentation.clear()
        if projection is not None:
            projection.ready.clear()
            projection.set_priority('rear', False)
            projection.allow_start()
            projection.log_path = boot_output.with_suffix('.projection.jsonl')
            projection_status.set('모의 투사 대기' if args.projection_mock else 'CE USB 연결 시험 대기')
        worker = Thread(
            target=boot,
            args=(args.image, args.disk, args.seconds, messages, pointer, menu_button, closing, boot_output,
                  args.omap_public_rom, display_mode, args.software_gl_app, args.assist_navi_start,
                  args.assist_touch_calibration, args.app_volume, args.usb_port, args.libusb, panel,
                  args.save_state, args.usb_on_test, projection, args.auto_calibrate, args.boot_trace,
                  args.show_map_preview, args.host_utc_offset, int(clock_units), usb_clock_units, args.live_png),
            kwargs={'guest_audio_settings': guest_audio_settings, 'host_filetime': args.host_filetime,
                    'host_gl_backend': host_gl_backend, 'guest_rtc': args.guest_rtc, 'virtual_gps': args.virtual_gps,
                    'virtual_bluetooth': args.virtual_bluetooth, 'vid1_host_backend': vid1_backend,
                    'virtual_camera': args.virtual_camera, 'gps_pulses_per_km': args.gps_pulses_per_km,
                    'virtual_radio': args.virtual_radio, 'virtual_dmb': args.virtual_dmb,
                    'dmb_transport': dmb_transport, 'gps_protocol': active_gps_protocol,
                    'dmb_connected': dmb_input.get() if args.virtual_dmb else False,
                    'stock_phone_event_guard': args.guard_stock_phone_null_event},
            daemon=True,
        )
        ignition_on.configure(state='disabled')
        ignition_off.configure(state='normal')
        menu_control.configure(state='normal')
        if args.virtual_gps:
            gps_label.set('GNB 기동' if active_gps_protocol == 'gnb' else '진단 NMEA')
            for index, entry in enumerate(gps_entries):
                entry.configure(state='normal' if active_gps_protocol == 'nmea' or index == 2 else 'disabled')
            vehicle_status.set('GPS1 속도 펄스 대기')
            change_gps(during_boot=True)
        if args.virtual_bluetooth:
            panel.put(('bluetooth', bluetooth_connected.get()))
            bluetooth_status.set('순정 초기화 대기' if bluetooth_connected.get() else '분리됨')
            bluetooth_host.set('Windows 어댑터 확인 중')
        if args.virtual_camera:
            camera_input.set(True)
        if args.virtual_radio:
            radio_status.set('가상 라디오 · 초기화 대기')
            if guest_audio_settings is not None:
                radio_monitor.set(False)
        worker.start()

    def power_off():
        nonlocal power_stopping, power_error
        if worker is None or not worker.is_alive() or power_stopping:
            return
        power_stopping = True
        power_error = None
        status.set('시동 끄는 중 · 게스트 저장 대기')
        ignition_off.configure(state='disabled')
        menu_control.configure(state='disabled')
        rear_control.configure(state='disabled')
        if projection is not None:
            projection.stop.set()
        closing.set()

    def refresh():
        nonlocal picture, guest_visible, navigation_ready, idle, last_heartbeat, guest_seconds, touches
        nonlocal displayed_frame, stock_frame, projected_frame
        nonlocal map_view, map_picture
        nonlocal power_stopping, power_error
        nonlocal perf_wall, perf_cpu, perf_frames, perf_submit_ms, perf_label, scanout_to_tk_ms
        if window_closing:
            if worker.is_alive():
                root.after(100, refresh)
            else:
                save_presentation()
                if gpu_usage is not None:
                    gpu_usage.close()
                root.destroy()
            return
        latest_frame = None
        while True:
            try:
                kind, payload = messages.get_nowait()
            except Empty:
                break
            if kind == 'frame':
                latest_frame = payload
            elif kind == 'map':
                if not args.show_map_preview:
                    continue
                if map_view is None:
                    window = tk.Toplevel(root)
                    window.title('GD13MY 순정 지도 — 소프트웨어 렌더링')
                    window.resizable(False, False)
                    window.protocol('WM_DELETE_WINDOW', window.withdraw)
                    map_view = tk.Label(window, borderwidth=0)
                    map_view.pack()
                map_picture = tk.PhotoImage(data=payload, format='png')
                map_view.configure(image=map_picture)
            elif kind == 'heartbeat':
                guest_seconds, touches = payload
                last_heartbeat = monotonic()
            elif kind == 'navigation_ready':
                navigation_ready = True
                rear_control.configure(state='normal')
                beep_control.configure(state='normal')
                if not menu_button.is_set():
                    input_status.set('내비 로딩 완료 · F2로 메뉴 열기')
            elif kind == 'menu':
                input_status.set(payload)
            elif kind == 'usb':
                usb_status.set(payload)
            elif kind == 'guest_audio':
                audio_status.set(payload)
            elif kind == 'stock_media':
                muted, level = payload
                stock_mute.set(muted)
                stock_level.set(level)
            elif kind == 'host_gl' and args.software_gl_app:
                backend, renderer = payload
                label = 'GPU' if backend == 'hardware' else '소프트웨어'
                gl_status.set(f'호스트 OpenGL · {label} · {renderer}')
            elif kind == 'projection':
                projection_status.set(payload)
            elif kind == 'bluetooth':
                labels = {'waiting for guest reset': '순정 초기화 대기', 'disconnected': '분리됨',
                          'UART ready': 'UART 기동 완료', 'startup overrun': 'UART 기동 오류',
                          'powered off': '모듈 종료됨'}
                bluetooth_status.set(labels.get(payload, payload))
            elif kind == 'bluetooth_host':
                bluetooth_host.set(payload)
            elif kind == 'vid1':
                vid1_status.set(payload)
            elif kind == 'radio':
                frequency = payload['frequency_khz']
                units = f'{frequency} kHz' if payload['band'] == 'AM' else f'{frequency / 1000:.1f} MHz'
                radio_status.set(f"{payload['band']} {units} · 모의 신호 {payload['virtual_signal']}%")
            elif kind == 'dmb':
                present, locked, streaming, transfers = payload
                dmb_status.set(f'181.280 MHz · SPI3 DMA {transfers:,}회' if streaming else
                               '181.280 MHz · 시험 채널 동기화' if locked else
                               '가상 DMB · 채널 검색 대기' if present else '가상 DMB · 분리됨')
            elif kind == 'vehicle_sensors':
                vehicle_status.set(f"GPS1 속도 펄스 확인 {payload['acknowledged']:,}/{payload['emitted']:,}")
            elif kind == 'gnb_status':
                gps_label.set(f'GNB 기동 {payload:,}회')
            elif kind == 'idle':
                idle = True
            elif kind == 'resumed':
                idle = False
                last_heartbeat = monotonic()
            else:
                label = '실행 종료' if kind == 'stopped' else '실행 오류'
                if kind == 'error' or payload == 'guest_error':
                    power_error = payload
                status.set(f'{label} · {payload}')
                input_status.set('이 창에 마지막 게스트 화면이 남아 있습니다.')
                menu_control.configure(state='disabled')
        if latest_frame is not None:
            stock_frame, _ = latest_frame
            if not guest_visible:
                guest_visible = True
                root.title('GD13MY 순정 펌웨어 — 게스트 화면')
        if power_stopping and not worker.is_alive():
            power_stopping = False
            stock_frame = None
            if map_view is not None:
                map_view.withdraw()
            status.set(f'시동 꺼짐 · 게스트 오류: {power_error}' if power_error else '시동 꺼짐')
            input_status.set('같은 창에서 시동을 다시 켤 수 있습니다.')
            ignition_on.configure(state='normal')
        elif not worker.is_alive():
            ignition_on.configure(state='normal')
            ignition_off.configure(state='disabled')
            rear_control.configure(state='disabled')
        if not worker.is_alive():
            save_presentation()
        projected_frame = projection.frame() if projection is not None else None
        frame = projected_frame if projected_frame is not None else stock_frame
        if frame is not displayed_frame:
            started = monotonic()
            picture = tk.PhotoImage(data=frame, format='PPM') if frame is not None else None
            canvas.itemconfigure(viewport, image=picture or '')
            displayed_frame = frame
            if frame is not None:
                perf_frames += 1
                perf_submit_ms = (monotonic() - started) * 1000
            if frame is not None and projected_frame is None:
                phase = 'ready' if navigation_ready else 'boot'
                stats = presentation.setdefault(phase, {'frames': 0, 'tk_seconds': 0.0,
                                                         'first_submit': started, 'last_submit': started})
                stats['frames'] += 1
                stats['tk_seconds'] += monotonic() - started
                stats['last_submit'] = started
                if latest_frame is not None:
                    scanout_to_tk_ms = (monotonic() - latest_frame[1]) * 1000
                    stats['scanout_to_tk_samples'] = stats.get('scanout_to_tk_samples', 0) + 1
                    stats['scanout_to_tk_total_ms'] = stats.get('scanout_to_tk_total_ms', 0) + scanout_to_tk_ms
                    stats['scanout_to_tk_peak_ms'] = max(stats.get('scanout_to_tk_peak_ms', 0), scanout_to_tk_ms)
                else:
                    scanout_to_tk_ms = None
        if worker.is_alive() and not power_stopping:
            now = monotonic()
            elapsed = now - perf_wall
            if elapsed >= 1:
                cpu = process_time()
                if gpu_usage is not None:
                    usage = gpu_usage.sample()
                    gpu_status.set('GPU 엔진 최대 —' if usage is None else f'GPU 엔진 최대 {usage:.0f}%')
                perf_label = (f' · CPU {(cpu - perf_cpu) / elapsed:.0%}'
                              f' · 갱신 {perf_frames / elapsed:.1f}/s · Tk {perf_submit_ms:.1f}ms')
                if projected_frame is None and scanout_to_tk_ms is not None:
                    perf_label += f' · LCD→Tk {scanout_to_tk_ms:.1f}ms'
                perf_wall, perf_cpu, perf_frames = now, cpu, 0
            if idle:
                activity = '게스트 대기 중'
            elif last_heartbeat is not None and monotonic() - last_heartbeat > 6:
                activity = '게스트 진행 신호 대기 중'
            else:
                activity = '실행 중' if guest_visible else '부팅 중'
            status.set(f'{activity} · 게스트 {guest_seconds}초 · 터치 {touches}회{perf_label}')
        root.after(33, refresh)

    def close():
        nonlocal window_closing
        window_closing = True
        root.after_cancel(topmost_timer)
        status.set('에뮬레이터 종료 중')
        if projection is not None:
            projection.stop.set()
        closing.set()

    def contact(event, down):
        nonlocal pressed
        if not guest_visible or not worker.is_alive() or power_stopping:
            return
        x, y = max(0, min(799, event.x)), max(0, min(479, event.y))
        if down and pressed is None:
            pressed = 'projection' if projected_frame is not None else 'stock'
            action = 'ACTION_DOWN'
        elif pressed is not None:
            action = 'ACTION_MOVED' if down else 'ACTION_UP'
        else:
            return
        if pressed == 'projection':
            projection.queue('pointer', action, x, y)
        else:
            # A quick desktop click can otherwise release before the .061 touch driver debounces it.
            for _ in range(6 if action == 'ACTION_DOWN' else 1):
                pointer.put((x, y, down))
        if not down:
            pressed = None

    def open_navigation_menu():
        if worker.is_alive() and not power_stopping:
            if projection is not None and projection.running:
                projection.stop.set()
            menu_button.set()
            input_status.set('F2 요청 접수' if navigation_ready else 'F2 요청 접수 · 내비 로딩 후 전송')

    def queue_panel(button):
        if guest_visible and worker.is_alive() and not power_stopping:
            panel.put(button)

    if args.virtual_bluetooth:
        bluetooth_bar = tk.Frame(root)
        bluetooth_bar.pack(fill='x', padx=8, pady=4)
        bluetooth_connected = tk.BooleanVar(value=False)
        bluetooth_status = tk.StringVar()
        bluetooth_host = tk.StringVar()
        tk.Checkbutton(bluetooth_bar, text='실험 Bluetooth · COM4', variable=bluetooth_connected,
                       command=lambda: queue_panel(('bluetooth', bluetooth_connected.get()))).pack(side='left')
        tk.Label(bluetooth_bar, textvariable=bluetooth_status).pack(side='left', padx=8)
        tk.Label(bluetooth_bar, textvariable=bluetooth_host).pack(side='right', padx=8)

    if args.virtual_gps:
        from gd13my_gnss import GnssFix

        gps_bar = tk.Frame(root)
        gps_bar.pack(fill='x', padx=8, pady=4)
        gps_connected = tk.BooleanVar(value=False)
        gps_mode = tk.StringVar(value=args.gps_protocol)
        gps_fields = [tk.StringVar(value=value) for value in ('37.4700', '127.0400', '0', '0')]
        gps_label = tk.StringVar()
        gps_entries = []

        def change_gps(during_boot=False):
            try:
                if active_gps_protocol == 'gnb':
                    fix = GnssFix(speed=float(gps_fields[2].get()))
                else:
                    fix = GnssFix(*(float(field.get()) for field in gps_fields))
            except ValueError:
                input_status.set('위도·경도·속도·방향 값을 확인하세요.')
                return
            update = ('gps', (gps_connected.get(), fix))
            if during_boot:
                panel.put(update)
            else:
                queue_panel(update)

        tk.Checkbutton(gps_bar, textvariable=gps_label, variable=gps_connected, command=change_gps).pack(side='left')
        vehicle_status = tk.StringVar(value='GPS1 속도 펄스 대기')
        tk.Label(gps_bar, textvariable=vehicle_status).pack(side='right')
        for label, field in zip(('위도', '경도', 'km/h', '방향 °'), gps_fields):
            tk.Label(gps_bar, text=label).pack(side='left', padx=(6, 2))
            entry = tk.Entry(gps_bar, width=8, textvariable=field)
            entry.pack(side='left')
            gps_entries.append(entry)
        tk.Button(gps_bar, text='적용', command=change_gps).pack(side='left', padx=6)
        tk.Label(gps_bar, text='다음 시동').pack(side='left')
        tk.OptionMenu(gps_bar, gps_mode, 'nmea', 'gnb').pack(side='left')

    def panel_button(label, key, button):
        tk.Button(bezel, text=label, command=lambda: queue_panel(button)).pack(side='left', padx=3)
        root.bind_all(key, lambda _event: queue_panel(button))

    panel_button('현위치 (F3)', '<F3>', 'position')
    panel_button('목적지 (F4)', '<F4>', 'destination')
    panel_button('볼륨 − (F7)', '<F7>', 'volume_down')
    panel_button('볼륨 + (F8)', '<F8>', 'volume_up')
    root.bind_all('<F9>', lambda _event: queue_panel('clock_short'))
    root.bind_all('<F10>', lambda _event: queue_panel('clock_held'))
    bezel.bind('<MouseWheel>', lambda event: queue_panel('volume_up' if event.delta > 0 else 'volume_down'))
    if args.usb_port:
        tk.Button(bezel, text='USB 다시 연결', command=lambda: queue_panel('usb')).pack(side='right', padx=3)
    if projection is not None:
        if args.projection_mock:
            tk.Button(bezel, text='모의 투사',
                      command=lambda: worker.is_alive() and projection.ready.is_set() and projection.start()).pack(
                          side='right', padx=3)
        tk.Button(bezel, text='투사 종료', command=projection.stop.set).pack(side='right', padx=3)
        priority = tk.BooleanVar(value=False)

        def set_priority():
            projection.set_priority('stock', priority.get())

        tk.Checkbutton(bezel, text='순정 화면 우선', variable=priority, command=set_priority).pack(side='right')
        root.bind('<Escape>', lambda _event: projection.stop.set())
        root.bind('<FocusOut>', lambda _event: projection.queue('reset'))

        def projection_key(button, down):
            if down and projected_frame is None:
                return
            projection.queue('key', button, down)

        for key, button in (('F1', 'HOME'), ('F5', 'VOICE'), ('F6', 'SEEK_NEXT')):
            root.bind(f'<KeyPress-{key}>', lambda _event, button=button: projection_key(button, True))
            root.bind(f'<KeyRelease-{key}>', lambda _event, button=button: projection_key(button, False))

    sources = tk.Frame(root)
    sources.pack(fill='x', padx=8)
    for name, label in STOCK_SOURCE_LABELS.items():
        control = tk.Button(sources, text=label)
        for event, pressed in (('<ButtonPress-1>', True), ('<ButtonRelease-1>', False),
                               ('<KeyPress-space>', True), ('<KeyRelease-space>', False)):
            control.bind(event, lambda _event, name=name, pressed=pressed: queue_panel((name, pressed)))
        control.pack(side='left', padx=3)

    def set_reverse():
        active = reverse.get()
        if projection is not None:
            projection.set_priority('rear', active)
        queue_panel(('reverse', active))

    rear_control = tk.Checkbutton(sources, text='후진 신호 (가상)', variable=reverse, command=set_reverse,
                                  state='disabled')
    rear_control.pack(side='left', padx=6)
    beep_enabled = tk.BooleanVar(value=True)
    beep_control = tk.Checkbutton(sources, text='버튼음 (가상 효과음)', variable=beep_enabled,
                                  command=lambda: queue_panel(('beep', beep_enabled.get())), state='disabled')
    beep_control.pack(side='left', padx=6)
    if args.virtual_camera:
        camera_input = tk.BooleanVar(value=True)
        tk.Checkbutton(sources, text='가상 카메라 시험 영상', variable=camera_input,
                       command=lambda: queue_panel(('camera-input', camera_input.get()))).pack(side='left', padx=6)
    if args.virtual_radio:
        from gd13my_radio import VirtualRadio

        radio_bar = tk.Frame(root)
        radio_bar.pack(fill='x', padx=8, pady=4)
        radio_status = tk.StringVar(value='가상 라디오 · 초기화 대기')
        tk.Label(radio_bar, textvariable=radio_status).pack(side='left', padx=(0, 8))
        for band, name in VirtualRadio.BANDS.items():
            tk.Button(radio_bar, text=name,
                      command=lambda selected=band: queue_panel(('radio-band', selected))).pack(side='left', padx=2)
        for direction, label in ((-1, '이전 방송국'), (1, '다음 방송국')):
            tk.Button(radio_bar, text=label,
                      command=lambda step=direction: queue_panel(('radio-seek', step))).pack(side='left', padx=2)
        if guest_audio_settings is not None:
            radio_monitor = tk.BooleanVar(value=False)
            tk.Checkbutton(radio_bar, text='시험 방송 오디오', variable=radio_monitor,
                           command=lambda: queue_panel(('radio-audio', radio_monitor.get()))).pack(side='left', padx=4)
    if args.virtual_dmb:
        dmb_input = tk.BooleanVar(value=args.dmb_connected_at_boot)
        dmb_status = tk.StringVar(value='가상 DMB · 초기화 대기')
        dmb_bar = tk.Frame(root)
        dmb_bar.pack(fill='x', padx=8)
        tk.Checkbutton(dmb_bar, variable=dmb_input, text='실험 DMB 튜너',
                       command=lambda: queue_panel(('dmb-input', dmb_input.get()))).pack(side='left')
        tk.Label(dmb_bar, textvariable=dmb_status).pack(side='left')

    menu_control = tk.Button(controls, text='내비 메뉴 (F2)', command=open_navigation_menu)
    menu_control.pack(side='right', padx=8)
    root.bind_all('<F2>', lambda _event: open_navigation_menu())
    if guest_audio_settings is not None:
        audio_bar = tk.Frame(root)
        audio_bar.pack(fill='x', padx=8)
        audio_status = tk.StringVar(value='게스트 PCM 대기')
        tk.Label(audio_bar, textvariable=audio_status, anchor='w').pack(side='left')
        mute = tk.BooleanVar(value=guest_audio_settings.muted)
        stock_mute = tk.BooleanVar(value=False)
        stock_level = tk.IntVar(value=15)

        def mute_guest_audio():
            guest_audio_settings.muted = mute.get()

        def guest_audio_volume(value):
            guest_audio_settings.volume = float(value) / 100

        tk.Checkbutton(audio_bar, text='PC 음소거', variable=mute, command=mute_guest_audio).pack(side='right')
        volume_label = 'WAV 캡처 음량' if guest_audio_settings.capture_only else 'PC 스피커 음량'
        volume = tk.Scale(audio_bar, label=volume_label, from_=0, to=100, orient='horizontal',
                          length=160, command=guest_audio_volume)
        volume.set(round(100 * guest_audio_settings.volume))
        volume.pack(side='right', padx=3)
        tk.Checkbutton(audio_bar, text='순정 미디어 음소거', variable=stock_mute,
                       command=lambda: queue_panel(('stock-media-mute', stock_mute.get()))).pack(side='right', padx=3)
        media_scale = tk.Scale(audio_bar, label='순정 미디어 음량', from_=0, to=35, orient='horizontal',
                               length=118, variable=stock_level,
                               command=lambda level: queue_panel(('stock-media-volume', int(level))))
        media_scale.pack(side='right', padx=3)
    ignition_off = tk.Button(controls, text='시동 끄기', command=power_off)
    ignition_off.pack(side='right', padx=3)
    ignition_on = tk.Button(controls, text='시동 켜기', command=power_on)
    ignition_on.pack(side='right', padx=3)

    canvas.bind('<ButtonPress-1>', lambda event: contact(event, True))
    canvas.bind('<B1-Motion>', lambda event: contact(event, True))
    canvas.bind('<ButtonRelease-1>', lambda event: contact(event, False))
    root.protocol('WM_DELETE_WINDOW', close)
    root.attributes('-topmost', True)
    topmost_timer = root.after(1500, lambda: root.attributes('-topmost', False))
    root.after(100, refresh)
    power_on()
    root.mainloop()


if __name__ == '__main__':
    main()
