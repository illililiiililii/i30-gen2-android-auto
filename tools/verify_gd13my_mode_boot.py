"""Exercise settings through the stock menu in a fresh virtual-phone process.
Run once per step. Retain only DiskA3 sectors, never RAM or an app-volume overlay.
"""
import argparse
import hashlib
import io
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from time import monotonic

from PIL import Image
from pyfatfs.PyFatFS import PyFatFS

import verify_gd13my_virtual_phone as phone

CENTERS = dict(S=275, N=396, D=524, X=665)
MODE_PATH = '/i30-aa-accel.opt'


def selected(frame, x, y):
    # RGB565 rounding of the underline painted by i30_ui_control.
    red, green, blue = frame.getpixel((x, y))
    return abs(red-57) < 10 and abs(green-124) < 10 and abs(blue-183) < 10


def verify_sessions(previous, log, mode):
    if not log.startswith(previous):
        raise ValueError('Log rotated or prior records changed')
    sessions = log[len(previous):].split(b' usb_accessory_open ')
    if len(sessions) != 3:
        raise ValueError('Expected two new sessions')
    for session in sessions[1:]:
        modes = re.findall(rb' video_mode ([0-9]+) 0\n', session)
        if modes != [str(ord(mode)).encode()] or session.count(b' projection_cleanup ') != 1:
            raise ValueError('Missing runtime mode or teardown')


def trial(args, rest):
    original = phone.bench_settings
    out = Path(rest[rest.index('--output') + 1])
    image = Path(rest[rest.index('--image') + 1])
    with image.open('rb') as src:
        if hashlib.file_digest(src, 'sha256').hexdigest() != args.image_sha:
            raise ValueError('Unexpected trial image')
    if args.journal.exists() and not args.previous:
        raise FileExistsError(args.journal)
    if args.check and args.previous != args.mode:
        raise ValueError('Cold read requires the previously saved mode')
    state = {}

    def disk_settings(disk, staging, *unused):
        with disk.open('rb') as src:
            start, count = struct.unpack_from('<II', src.read(512), 486)
            src.seek(512*start)
            digest = hashlib.sha256(src.read(count*512)).digest()
        first = start + phone.DISK_START_LBA
        state.update(first=first, end=first+count, digest=digest, staging=staging)
        if not args.previous:
            return original(disk, staging, None, True)
        data = args.journal.read_bytes()
        if len(data) < 64 or hashlib.sha256(data[32:]).digest() != data[:32]:
            raise ValueError('Damaged DiskA3 journal')
        data = data[32:]
        if data[:32] != digest or (len(data)-32) % 516:
            raise ValueError('Wrong settings base or partial journal')
        saved = {}
        for i in range(32, len(data), 516):
            sector, payload = struct.unpack_from('<I512s', data, i)
            if not first <= sector < first+count or sector in saved:
                raise ValueError('Invalid DiskA3 overlay')
            saved[sector] = payload
        return saved

    class SettingsTrial(phone.NativeIntegrationRun):
        step = None
        due = 0
        retries = 0
        original_tap = phone.NativeMenuVideoRun.tap

        def tap(self, x, y):
            if (x, y) == self.native_menu_touch and self.step is None:
                self.step = 0
                self.due = monotonic() + 6
                self.capture_evidence('menu')
                self.original_tap(401, 145)
                return
            self.original_tap(x, y)

        def publish_frame(self):
            super().publish_frame()
            if self.step is None or self.step >= 7 or monotonic() < self.due:
                return
            _, raw = self.display.capture(self.cpu.mem_read, self.contains_ram)
            if not raw:
                return
            frame = Image.open(io.BytesIO(raw)).convert('RGB')
            (out / f'step-{self.step}.png').write_bytes(raw)
            self.due = monotonic() + 3
            if self.step == 0:
                self.original_tap(688, 106)
            elif self.step == 1:
                tab = frame.getpixel((685, 131))
                if tab != (74, 134, 181):
                    # The press can span several host seconds under CPU load.
                    # Wait for release without sending a second touch or accepting
                    # a pressed tab as selected.
                    if tab == (189, 207, 231) and frame.getpixel((106, 131)) == (74, 134, 181):
                        if self.retries >= 3:
                            raise RuntimeError('Other tab remained pressed')
                        self.retries += 1
                        return
                    if self.retries >= 3 or tab != (231, 239, 247):
                        raise RuntimeError('Other tab not visible')
                    self.retries += 1
                    self.original_tap(688, 106)
                    return
                self.original_tap(719, 181)
            elif self.step in (2, 3, 4):
                modes = [k for k, x in CENTERS.items() if selected(frame, x, 342)]
                self.log_milestone('settings', step=self.step, modes=modes,
                                   usb=selected(frame, 624, 252))
                if b'i30 Android Auto settings opened.' not in self.uart.output:
                    raise RuntimeError('Settings not reached')
                if self.step == 2:
                    if modes != [args.previous or 'S']:
                        raise RuntimeError('Unexpected initial selection')
                    if args.check:
                        if not selected(frame, 624, 252):
                            raise RuntimeError('USB audio not retained')
                        self.original_tap(565, 430)
                        self.step = 5
                        return
                    self.original_tap(CENTERS[args.mode], 318)
                elif modes != [args.mode]:
                    raise RuntimeError('Mode not selected')
                elif self.step == 3:
                    self.original_tap(624, 228)
                else:
                    if not selected(frame, 624, 252):
                        raise RuntimeError('USB audio not selected')
                    self.original_tap(696, 430)
            elif self.step == 5:
                if not args.check and b'i30 Android Auto settings saved.' not in self.uart.output:
                    raise RuntimeError('Save not confirmed')
                self.original_tap(755, 41)
            else:
                self.original_tap(*self.native_menu_touch)
            self.step += 1

        def run_window(self, seconds):
            # The provider is already installed. Inspect composed UYVY planes
            # even without --ce-ddraw-provider (which replaces the DLL).
            self.capture_ddraw = args.mode in ('D', 'X')
            with Path(rest[rest.index('--disk')+1]).open('rb') as disk:
                previous = phone.read_field_log(disk, self.card, state['staging'])
                report = super().run_window(seconds)
                log = phone.read_field_log(disk, self.card, state['staging'])
            (out/'field.log').write_bytes(log)
            if self.step != 7:
                raise RuntimeError(f'Settings UI did not finish (step {self.step}, stop {report.get("stop")})')
            with PyFatFS(str(state['staging']/'settings-partition.img'), read_only=True) as fs:
                mode = fs.readbytes(MODE_PATH)
                if mode != args.mode.encode() or not fs.isfile('/i30-aa-usb-audio.opt'):
                    raise RuntimeError('Persisted settings mismatch')
            data = bytearray(state['digest'])
            for sector, block in sorted(self.card.overlay.items()):
                if state['first'] <= sector < state['end']:
                    data.extend(struct.pack('<I512s', sector, block))
            verify_sessions(previous, log, args.mode)
            if not self.manual_reopened:
                raise RuntimeError('Settings and projection sequence incomplete')
            pending = args.journal.with_name(args.journal.name + '.next')
            with pending.open('xb') as dest:
                dest.write(hashlib.sha256(data).digest() + data)
            return report

    def stage(*a, **kw):
        if shutil.disk_usage(args.journal.parent).free < 850*1024**2:
            raise OSError('Staging reserve')
        kw['dir'] = args.journal.parent
        return tempfile.TemporaryDirectory(*a, **kw)

    phone.NativeIntegrationRun = SettingsTrial
    phone.TemporaryDirectory = stage
    phone.bench_settings = disk_settings
    sys.argv = [sys.argv[0], *rest]
    try:
        phone.main()
    except SystemExit as exc:
        if exc.code == 0:
            args.journal.with_name(args.journal.name + '.next').replace(args.journal)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--journal', type=Path, required=True)
    parser.add_argument('--image-sha', required=True)
    parser.add_argument('--mode', choices=CENTERS, required=True)
    parser.add_argument('--previous', choices=CENTERS)
    parser.add_argument('--check', action='store_true')
    trial(*parser.parse_known_args())
