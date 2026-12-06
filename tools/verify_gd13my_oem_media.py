"""Boot stock CE with an OEM USB image and a disposable installer launcher."""

import argparse
import json
from pathlib import Path
import shutil
from struct import unpack_from
from tempfile import TemporaryDirectory

from pyfatfs.PyFatFS import PyFatFS

from build_gd13my_diska import PARTITION_OFFSET
import emulate_gd13my
from emulate_gd13my import KernelRun, ROM_PATH
from gd13my_mmio import ReadOnlyHsMmc
from gd13my_usb_storage import ReadOnlyUsbStorage
from verify_gd13my_accel import ROOT, build, rom_exports
from view_gd13my import AppPartitionOverlay, DISK_START_LBA


API = ('CreateFileW', 'ReadFile', 'CloseHandle', 'Sleep', 'CreateProcessW', 'WaitForSingleObject',
       'OutputDebugStringW', 'ExitThread')


def sector_ranges(sectors):
    ranges = []
    for lba in sorted(sectors):
        if ranges and lba == ranges[-1][1] + 1:
            ranges[-1][1] = lba
        else:
            ranges.append([lba, lba])
    return ranges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disk', required=True, type=Path, help='Stock compact DiskA source')
    parser.add_argument('--media', required=True, type=Path, help='Stock full internal media source')
    parser.add_argument('--usb-disk', required=True, type=Path, help='Read-only official update media image')
    parser.add_argument('--compiler', type=Path, help='ARM GNU compiler for the isolated launch probe')
    parser.add_argument('--stock-launcher', action='store_true', help='Boot with the stock DiskA applications')
    parser.add_argument('--seconds', default=140, type=int, choices=range(1, 301), metavar='1..300')
    parser.add_argument('--boot-clock-mhz', default=64, type=float, help='Virtual CPU rate (64 MHz reaches DiskB)')
    parser.add_argument('--frame', type=Path, help='Save the final guest LCD frame to a new PNG')
    parser.add_argument('--volatile-writes', action='store_true', help='Permit internal MMC writes only in RAM')
    args = parser.parse_args()
    if not 0.5 <= args.boot_clock_mhz <= 64:
        parser.error('Choose a virtual boot rate from 0.5 to 64 MHz')
    if args.frame and args.frame.exists():
        parser.error('--frame requires a new output path')
    if not args.stock_launcher and args.compiler is None:
        parser.error('--compiler is required for the isolated launch probe')
    emulate_gd13my.VIRTUAL_CPU_UNITS_PER_SECOND = round(args.boot_clock_mhz * 1_000_000)

    with TemporaryDirectory(dir=ROOT / 'build') as folder:
        work = Path(folder)
        disk = args.disk
        if not args.stock_launcher:
            exe, _ = build(args.compiler.resolve(strict=True), work, work, rom_exports(), 'i30-oem-media', API,
                           (ROOT / 'src/ce/experiments/ce_oem_media_probe.c',))
            disk = work / 'diska.img'
            shutil.copyfile(args.disk, disk)
            with PyFatFS(str(disk), offset=PARTITION_OFFSET, preserve_case=True) as fs:
                startup, = (path for path in fs.walk.files('/Application')
                            if path.casefold() == '/application/ucomh_new.exe')
                fs.remove(startup)
                fs.writebytes(startup, exe.read_bytes())
        with (disk.open('rb') as app, args.media.open('rb') as media,
              args.usb_disk.open('rb') as removable):
            backing = AppPartitionOverlay(media, app)
            end = DISK_START_LBA + args.media.stat().st_size // 512
            writes = (0, end) if args.volatile_writes else None
            card = ReadOnlyHsMmc(backing, first_lba=DISK_START_LBA, writable_lbas=writes)
            usb = ReadOnlyUsbStorage(removable)
            run = KernelRun(ROM_PATH.read_bytes(), 'gd13my', 'boot', card=card, guest_exceptions=True,
                            virtual_timer=True, timer_irq=True, boot_trace=True, musb=usb.controller,
                            display=args.frame is not None)
            usb.attach_on_stock_startup(run.cpu)
            report = run.run(instructions=0, seconds=args.seconds)
            if args.frame:
                report['frame'] = run.capture_frame(args.frame)
            media.seek(0)
            mbr = media.read(512)
            partitions = []
            for i in range(4):
                start, size = unpack_from('<II', mbr, 454 + 16 * i)
                if size:
                    first = DISK_START_LBA + start
                    partitions.append({'index': i, 'lba': [first, first + size - 1],
                                       'overlay_sectors': sum(first <= lba < first + size for lba in card.overlay)})
            report.update(usb_storage=usb.report(), write_scope='volatile' if writes else 'read-only',
                          stock_launcher=args.stock_launcher, overlay_lba_ranges=sector_ranges(card.overlay),
                          internal_partitions=partitions)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
