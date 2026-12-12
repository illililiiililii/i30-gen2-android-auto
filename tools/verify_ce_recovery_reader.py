"""Read-only CE recovery scan in an isolated boot with a disposable launcher."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from pyfatfs.PyFatFS import PyFatFS

import emulate_gd13my

from gd13my_recovery_preflight import locked_image, MANIFEST_SHA256, ROM_SHA256
from gd13my_usb_32k import staged_usb_32k
from verify_gd13my_oem_media import (AppPartitionOverlay, DISK_START_LBA, OemMediaRun, PARTITION_OFFSET,
                                     ReadOnlyHsMmc, ReadOnlyUsbStorage, sector_ranges,
                                     disk_partition_ranges, read_update_journal)

STOCK = 'fbc28c58aafc216463b8cc248d213cd60b5de13e5a3dbb329776256a4adc73db'
READER = '436fab4c263b1c2c295ab25e8c2ab1d10c35fdb9339c00d02a81b4c3a44f9e06'


def pinned(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(path)
    return data


class ReaderRun(OemMediaRun):
    def service_panel(self):
        now = monotonic() - self.boot_started
        if now >= self.next_log and self.output.with_suffix('.stop').exists():
            self.closing.set()
        data = self.uart.output[max(0, self.previous - 40):]
        self.previous = len(self.uart.output)
        for tag in ('waiting', 'start', 'APP verified', '57 matched', 'rejected', 'unavailable'):
            if tag not in self.scan_events and ('GD13MY reader ' + tag).encode() in data:
                self.scan_events[tag] = self.snapshot(now)
                print(tag, self.scan_events[tag], flush=True)
                if tag in ('57 matched', 'rejected', 'unavailable'):
                    self.closing.set()
        if now >= self.next_log:
            print(self.snapshot(now), flush=True)
            self.next_log = now + 20
        return super().service_panel()

    def snapshot(self, now):
        return dict(seconds=round(now, 2), writes=dict(self.card.write_outcomes),
                    lbas=len(self.card.overlay), usb_bytes=self.usb.image.served,
                    uart=len(self.uart.output))


def verified(report):
    """Only a complete ordered scan with no observed storage writes can pass."""
    phases = ('waiting', 'start', 'APP verified', '57 matched')
    events = report['events']
    media = report['media']
    writes = {24, 25, 28, 29, 38}
    return (report['stop'] == 'guest_stopped' and report['reader'] == READER
            and report['rom_sha256'] == ROM_SHA256 and report['stage']['files_verified'] == 57
            and set(events) == set(phases)
            and all(events[a]['seconds'] < events[b]['seconds'] for a, b in zip(phases, phases[1:]))
            and events['57 matched']['usb_bytes'] >= 2678807408
            and not report['serial_capture']['truncated_bytes']
            and not report['writes'] and not report['ranges']
            and not media['write_outcomes'] and not media['recent_sector_writes']
            and not any(int(cmd) in writes and n for cmd, n in media['commands'].items())
            and not any(cmd in ('0a', '2a', 'aa', '8a') and n for cmd, n in report['usb']['scsi'].items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'bundle', 'reader', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--settings', type=Path, help='Existing fresh-prepare journal, DiskA3 only')
    p.add_argument('--seconds', type=int, default=180)
    p.add_argument('--boot', action='store_true', help='Only after closing all other CE guests')
    args = p.parse_args()
    args.output.mkdir(exist_ok=False)
    boot = args.base / 'build/recovery/media'
    rom = pinned(args.base / 'firmware/extracted/GD13MY/BSP/0002dfc7_kernel', ROM_SHA256)
    reader = pinned(args.reader, READER)
    with TemporaryDirectory(dir=args.output) as scratch, ExitStack() as stack:
        stack.enter_context(locked_image(args.bundle / 'manifest.json'))
        expected = json.loads(pinned(args.bundle / 'manifest.json', MANIFEST_SHA256))['files']
        disk = Path(scratch) / 'diska.img'
        disk.write_bytes(pinned(boot / 'stock-diska.img', STOCK))
        with PyFatFS(str(disk), offset=PARTITION_OFFSET, preserve_case=True) as fs:
            name, = [n for n in fs.walk.files('/Application') if n.lower() == '/application/ucomh_new.exe']
            fs.remove(name)
            fs.writebytes(name, reader)
        with PyFatFS(str(disk), offset=PARTITION_OFFSET, read_only=True) as fs:
            if fs.readbytes(name) != reader:
                raise ValueError('Launcher readback')
        for key in expected:
            stack.enter_context(locked_image(args.bundle / 'USB' / key))
        source = stack.enter_context(locked_image(args.base / 'build/accel-recovery-trial/rescue.img'))
        image, stage = staged_usb_32k(source, args.bundle, stack)
        print(stage, flush=True)
        if stage['files_verified'] != 57:
            raise ValueError(stage)
        if not args.boot:
            return
        image.served = 0
        read = image.read

        def count(size):
            data = read(size)
            image.served += len(data)
            return data

        image.read = count
        media = stack.enter_context(locked_image(boot / 'gd13my-media-v2.img'))
        app = stack.enter_context(locked_image(disk))
        backing = AppPartitionOverlay(media, app)
        end = DISK_START_LBA + (boot / 'gd13my-media-v2.img').stat().st_size // 512
        card = ReadOnlyHsMmc(backing, first_lba=DISK_START_LBA, writable_lbas=(0, end))
        if args.settings:
            stack.enter_context(locked_image(args.settings))
            pinned(args.settings, '9cd44a8a0167a1a581e1163b447bcf768a80881d81136948b10c43683d329bd8')
            media.seek(0)
            parts = disk_partition_ranges(media.read(512))
            lo, hi = next(p['lba'] for p in parts if p['index'] == 2)
            seed = read_update_journal(args.settings, parts)
            card.initial_sectors.update({k: v for k, v in seed.items() if lo <= k <= hi})
        print('DiskA3 seed sectors', len(card.initial_sectors), flush=True)
        usb = ReadOnlyUsbStorage(image)
        # CE EXEs share low VAs. AutoStartUp, Touch_Calib and AVNSysInit
        # entry telemetry would run Python inside unrelated reader loops.
        # Keep all kernel, MMC, USB and CoreDLL instrumentation active.
        with patch.object(emulate_gd13my, 'UI_MODULES', {'gwes.dll', 'ddi.dll'}):
            run = ReaderRun(rom, card, usb, args.output / 'reader.png',
                            attach_marker=b"GD13MY reader waiting", ui_control=None,
                            assist_navigation=False, micom_version=None)
        run.scan_events = {}
        run.next_log = 0
        run.previous = 0
        run.uart.trace_limit = 32 * 1024 * 1024
        # The existing delayed attach mode avoids a hot code hook at reader VA 0x12160.
        report = run.run_window(args.seconds)
        report.pop('serial', None)
        report.update(settings_sectors=len(card.initial_sectors), stage=stage, reader=READER,
                      events=run.scan_events, usb=usb.report(),
                      writes=dict(card.write_outcomes), ranges=sector_ranges(card.overlay))

        (args.output / 'report.json').write_text(json.dumps(report, indent=2))
        print(report['stop'], run.scan_events, flush=True)
        if not verified(report):
            raise SystemExit(1)


if __name__ == '__main__':
    main()
