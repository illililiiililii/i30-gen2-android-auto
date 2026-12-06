"""Boot stock CE with an OEM USB image and a disposable installer launcher."""

import argparse
import json
from pathlib import Path
from queue import SimpleQueue
import shutil
from struct import unpack_from
from tempfile import TemporaryDirectory
from threading import Event

from pyfatfs.PyFatFS import PyFatFS
from unicorn import UC_HOOK_CODE

from build_gd13my_diska import PARTITION_OFFSET
import emulate_gd13my
from emulate_gd13my import KernelRun, ROM_PATH
from gd13my_arm import RM, translate
from gd13my_mmio import ReadOnlyHsMmc
from gd13my_usb_storage import ReadOnlyUsbStorage
from inspect_firmware import pe
from verify_gd13my_accel import ROOT, build, rom_exports
from view_gd13my import AppPartitionOverlay, DISK_START_LBA, WindowedRun


API = ('CreateFileW', 'ReadFile', 'CloseHandle', 'Sleep', 'CreateProcessW', 'WaitForSingleObject',
       'OutputDebugStringW', 'ExitThread')


class IgnoreViewerMessages:
    def put(self, _message):
        pass


class OemMediaRun(WindowedRun):
    def __init__(self, image, card, usb, frame, *, attach_marker):
        super().__init__(image, card, IgnoreViewerMessages(), SimpleQueue(), Event(), Event(),
                         frame, display_mode=2, auto_calibrate=True, boot_trace=True, musb=usb.controller)
        self.usb = usb
        self.attach_marker = attach_marker
        self.usb_ready_ticks = None
        self.usb_attached_ticks = None

    def poll_devices(self, cpu):
        super().poll_devices(cpu)
        if self.attach_marker is None:
            return
        ticks = self.clock_ticks()
        if self.usb_ready_ticks is None and self.attach_marker in self.uart.output:
            self.usb_ready_ticks = ticks
        if self.usb_ready_ticks is not None and ticks - self.usb_ready_ticks >= 2 * emulate_gd13my.TIMER_HZ:
            self.usb.controller.set_cable(True, high_speed=self.usb.high_speed)
            self.usb_attached_ticks = ticks
            self.attach_marker = None


def trace_oem_installer(run, path):
    data = path.read_bytes()
    image = pe(data)
    if image is None or image['machine'] not in ('0x1c0', '0x1c2') or image['image_base'] != '0x10000':
        raise ValueError('Installer trace requires the original GD13MY ARM PE layout')
    text, = (section for section in image['sections'] if section['name'] == '.text')
    reports = {}

    def record(cpu, address, _size, expected):
        name, opcodes = expected
        target = translate(cpu, address)
        if target and target.physical is not None and run.contains_ram(target.physical, len(opcodes)):
            if bytes(cpu.mem_read(target.physical, len(opcodes))) == opcodes:
                reports.setdefault(name, {'va': hex(address), 'ticks': run.clock_ticks(),
                                          'r0': hex(cpu.reg_read(RM[0])), 'r1': hex(cpu.reg_read(RM[1]))})

    checkpoints = {
        'entry': 0x10000 + int(image['entry_rva'], 16),
        'find_ucomh_return': 0x24260,
        'pre_init_message': 0x242c4,
        'pre_init_message_return': 0x242c8,
        'start_update_message': 0x24308,
        'start_update_message_return': 0x2430c,
        'manifest_crc_parent': 0x20af4,
    }
    for name, address in checkpoints.items():
        offset = address - 0x10000 - text['rva']
        if not 0 <= offset <= text['raw_size'] - 12:
            raise ValueError('Installer checkpoint outside its executable section')
        start = text['raw_pointer'] + offset
        run.cpu.hook_add(UC_HOOK_CODE, record, (name, data[start:start + 12]), begin=address, end=address)
    return reports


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
    launch_arg = parser.add_mutually_exclusive_group()
    launch_arg.add_argument('--stock-launcher', action='store_true', help='Boot with the stock DiskA applications')
    launch_arg.add_argument('--probe-with-stock-handler', action='store_true',
                            help='Replace only SAFPlayer in a disposable DiskA to probe while stock UComH runs')
    parser.add_argument('--seconds', default=140, type=int, choices=range(1, 301), metavar='1..300')
    parser.add_argument('--boot-clock-mhz', default=64, type=float, help='Virtual CPU rate (64 MHz reaches DiskB)')
    parser.add_argument('--frame', type=Path, help='Save the final guest LCD frame to a new PNG')
    parser.add_argument('--trace-installer', type=Path, help='Trace selected native instructions using the original install.exe')
    parser.add_argument('--calibrate', action='store_true', help='Replay stock touchscreen calibration through virtual input')
    attach_arg = parser.add_mutually_exclusive_group()
    attach_arg.add_argument('--attach-after-calibration', dest='attach_marker', action='store_const',
                            const='Calib file write BuffLen',
                            help='Insert virtual USB media after WinCE saves touch calibration')
    attach_arg.add_argument('--attach-after-registration', dest='attach_marker', action='store_const',
                            const='Complete register process -- PATH_Av in CStateStandBy',
                            help='Insert virtual USB media after the stock system manager registers the AV path')
    writes_arg = parser.add_mutually_exclusive_group()
    writes_arg.add_argument('--volatile-writes', action='store_true', help='Permit internal MMC writes only in RAM')
    writes_arg.add_argument('--volatile-partition', type=int, choices=range(4),
                            help='Permit RAM-only writes in one internal MBR partition')
    args = parser.parse_args()
    if not 0.5 <= args.boot_clock_mhz <= 64:
        parser.error('Choose a virtual boot rate from 0.5 to 64 MHz')
    if args.frame and args.frame.exists():
        parser.error('--frame requires a new output path')
    if args.calibrate and not args.frame:
        parser.error('--calibrate requires --frame for its serial log and final screen')
    if args.attach_marker and not args.calibrate:
        parser.error('Delayed attachment requires --calibrate')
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
            probe_path = ('/application/navi/safplayer.exe' if args.probe_with_stock_handler
                          else '/application/ucomh_new.exe')
            with PyFatFS(str(disk), offset=PARTITION_OFFSET, preserve_case=True) as fs:
                startup, = (path for path in fs.walk.files('/Application')
                            if path.casefold() == probe_path)
                fs.remove(startup)
                fs.writebytes(startup, exe.read_bytes())
        with (disk.open('rb') as app, args.media.open('rb') as media,
              args.usb_disk.open('rb') as removable):
            mbr = media.read(512)
            partitions = []
            for index in range(4):
                start, size = unpack_from('<II', mbr, 454 + 16 * index)
                if size:
                    first = DISK_START_LBA + start
                    partitions.append({'index': index, 'lba': [first, first + size - 1]})
            backing = AppPartitionOverlay(media, app)
            end = DISK_START_LBA + args.media.stat().st_size // 512
            writes = (0, end) if args.volatile_writes else None
            if args.volatile_partition is not None:
                partition = next((entry for entry in partitions if entry['index'] == args.volatile_partition), None)
                if mbr[510:] != b'\x55\xaa' or partition is None or partition['lba'][1] >= end:
                    parser.error('Selected MBR partition must exist within the internal image')
                first, last = partition['lba']
                writes = (first, last + 1)
            card = ReadOnlyHsMmc(backing, first_lba=DISK_START_LBA, writable_lbas=writes)
            usb = ReadOnlyUsbStorage(removable)
            image = ROM_PATH.read_bytes()
            if args.calibrate:
                run = OemMediaRun(image, card, usb, args.frame,
                                  attach_marker=args.attach_marker.encode() if args.attach_marker else None)
            else:
                run = KernelRun(image, 'gd13my', 'boot', card=card, guest_exceptions=True,
                                virtual_timer=True, timer_irq=True, boot_trace=True, musb=usb.controller,
                                display=args.frame is not None)
            if not args.attach_marker:
                usb.attach_on_stock_startup(run.cpu)
            installer_trace = trace_oem_installer(run, args.trace_installer) if args.trace_installer else None
            report = run.run_window(args.seconds) if args.calibrate else run.run(instructions=0, seconds=args.seconds)
            if installer_trace is not None:
                report['native_installer'] = installer_trace
            if args.calibrate:
                report['calibration_contacts'] = sorted(run.calibration_points)
                report['usb_attached_ticks'] = run.usb_attached_ticks
                report['usb_attach_marker'] = args.attach_marker
            if args.frame:
                report['frame'] = run.capture_frame(args.frame)
            for partition in partitions:
                first, last = partition['lba']
                partition['overlay_sectors'] = sum(first <= lba <= last for lba in card.overlay)
            report.update(usb_storage=usb.report(), write_scope='volatile' if writes else 'read-only',
                          writable_lbas=writes,
                          stock_launcher=args.stock_launcher, probe_with_stock_handler=args.probe_with_stock_handler,
                          overlay_lba_ranges=sector_ranges(card.overlay),
                          internal_partitions=partitions)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
