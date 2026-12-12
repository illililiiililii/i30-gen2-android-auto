"""Boot stock CE with an OEM USB image and a disposable installer launcher."""

import argparse
from contextlib import ExitStack, nullcontext
from hashlib import sha256
import json
from pathlib import Path
from queue import SimpleQueue
import shutil
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

from pyfatfs.PyFatFS import PyFatFS
from unicorn import UC_HOOK_CODE

from build_gd13my_diska import PARTITION_OFFSET
import emulate_gd13my
from emulate_gd13my import KernelRun, ROM_PATH
from extract_spd import read_members
from gd13my_arm import RM, translate
from gd13my_mmio import ReadOnlyHsMmc
from gd13my_usb_storage import ReadOnlyUsbStorage
from inspect_firmware import pe
from verify_gd13my_accel import ROOT, build, rom_exports
from view_gd13my import (AppPartitionOverlay, DISK_START_LBA, IgnoreViewerMessages,
                         NAVIGATION_MENU_ACK, WindowedRun, navigation_consent_point)


API = ('CreateFileW', 'ReadFile', 'CloseHandle', 'Sleep', 'CreateProcessW', 'WaitForSingleObject',
       'OutputDebugStringW', 'ExitThread')
STOCK_MENU_PIXELS = ((40, 21, b'\xde\xdf\xe7'), (45, 42, b'\xde\xdf\xe7'),
                     (61, 35, b'\x08\x08\x29'), (596, 375, b'\xc6\xc3\xce'))


def save_volatile_journal(path, overlay):
    with path.open('xb') as journal:
        for lba, sector in sorted(overlay.items()):
            if len(sector) != 512:
                raise ValueError('Invalid RAM sector length')
            journal.write(pack('<I', lba) + sector)


class AppSnapshots:
    """Capture completed MMC blocks of the live OEM apply for later PC boots."""

    def __init__(self, folder, card):
        self.folder = folder
        self.card = card
        self.started_at = None
        self.reports = {}

    def checkpoint(self, name, report):
        if name == 'app_member_dispatch':
            self.started_at = self.card.write_outcomes['completed']
        if name == 'component_cleanup' and self.started_at is not None:
            self.capture('before-marker-removal', report['ticks'])

    def poll(self, ticks):
        if (self.started_at is not None and not self.reports
                and self.card.write_outcomes['completed'] - self.started_at >= 1024):
            self.capture('partial-app', ticks)

    def capture(self, label, ticks):
        save_volatile_journal(self.folder / f'{label}.bin', self.card.overlay)
        self.reports[label] = {'ticks': ticks, 'sectors': len(self.card.overlay),
                               'completed_writes': self.card.write_outcomes['completed']}


class OemMediaRun(WindowedRun):
    def __init__(self, image, card, usb, frame, *, attach_marker, ui_control, assist_navigation, micom_version,
                 virtual_recovery_input=False, attach_with_panel=False):
        self.virtual_recovery_input = virtual_recovery_input
        super().__init__(image, card, IgnoreViewerMessages(), SimpleQueue(), Event(), Event(),
                         frame, display_mode=2, auto_calibrate=True, boot_trace=True, musb=usb.controller if usb else None,
                         live_png=ui_control is not None, assist_navi_start=assist_navigation,
                         micom_version=micom_version)
        self.usb = usb
        self.attach_marker = attach_marker
        self.attach_with_panel = attach_with_panel
        self.usb_ready_ticks = None
        self.usb_attached_ticks = None
        self.ui_control = ui_control
        self.ui_replay = ()
        self.ui_commands = []
        self.next_control_poll = 0
        self.stop_at_installer = None
        self.stock_menu = None
        self.app_snapshots = None

    def read_mmio(self, cpu, offset, size, target):
        _, name, bank = target
        if self.virtual_recovery_input and name == 'GPIO1' and offset == 0x38 and size == 4:
            # Hold the external DATAIN line sampled by the stock GIO driver.
            bank.write(offset, size, bank.read(offset, size) | (1 << 2))
        return super().read_mmio(cpu, offset, size, target)

    def save_lcd_snapshot(self):
        from gd13my_display import scanout_png

        live = self.output.with_suffix('.live.png')
        staging = live.with_suffix('.tmp')
        staging.write_bytes(scanout_png(*self.last_frame_size, self.last_frame))
        staging.replace(live)

    def publish_frame(self):
        super().publish_frame()
        if self.stock_menu is None:
            return
        marks, serial = self.stock_menu, self.uart.output
        ticks = self.clock_ticks()
        if 'consent_tap' not in marks:
            point = navigation_consent_point(self.display, serial)
            if point is not None:
                self.send_panel_command(['tap', *map(str, point)])
                marks['consent_tap'] = ticks
        if b'BUTTON_PUSH_AGREE_ON' in serial and 'menu' not in marks:
            self.send_panel_command(['menu'])
            marks['menu'] = ticks
            self.menu_at = monotonic()
        if 'menu' in marks and NAVIGATION_MENU_ACK in serial:
            if b'CShotMngr::CreateShot(24)' in serial:
                marks.setdefault('menu_event', ticks)
                if self.display.scanout_matches(800, 480, STOCK_MENU_PIXELS):
                    marks['menu_rendered'] = ticks
                    self.closing.set()
            elif 'menu_retry' not in marks and monotonic() - self.menu_at >= 8:
                self.send_panel_command(['menu'])
                marks['menu_retry'] = ticks

    def service_panel(self):
        if self.stop_at_installer is not None:
            trace, checkpoint, settle_ticks = self.stop_at_installer
            # A stock reset handoff can park the CPU with the guest clock frozen.
            if checkpoint in trace and (self.idle_blocked or
                                        self.clock_ticks() >= trace[checkpoint]['ticks'] + settle_ticks):
                self.closing.set()

        index = len(self.ui_commands)
        if self.ui_replay:
            if index >= len(self.ui_replay) or self.clock_ticks() < self.ui_replay[index]['ticks']:
                return False
            command = self.ui_replay[index]['command']
        else:
            if self.ui_control is None or monotonic() < self.next_control_poll:
                return False
            self.next_control_poll = monotonic() + 0.25
            if not self.ui_control.is_file():
                return False
            commands = self.ui_control.read_text(encoding='utf-8-sig').splitlines()
            if index >= len(commands):
                return False
            command = commands[index].split()
        self.send_panel_command(command)
        return True

    def send_panel_command(self, command):
        record = {'command': command, 'ticks': self.clock_ticks()}
        if command and command[0] in ('source', 'display', 'menu', 'stop'):
            record['uart_offset'] = len(self.uart.output)
            record['lcd_sha256'] = sha256(self.last_frame).hexdigest() if self.last_frame else None
        if command == ['menu']:
            self.menu_button.set()
        elif command == ['stop']:
            self.closing.set()
        elif command == ['usb', 'attach'] and self.attach_with_panel and self.usb_attached_ticks is None:
            self.usb.controller.set_cable(True, high_speed=self.usb.high_speed)
            self.usb_attached_ticks = record['ticks']
        elif len(command) == 2 and command[0] == 'display' and command[1] in self.micom.DISPLAY_REQUESTS:
            self.micom.request_display(command[1])
        elif len(command) == 3 and command[0] == 'source' and command[2] in ('down', 'up'):
            sent = self.micom.panel_source(command[1], command[2] == 'down')
            record['micom_payloads'] = [payload.hex(' ') for payload in sent]
        elif len(command) == 3 and command[0] in ('tap', 'hold', 'doubletap'):
            x, y = map(int, command[1:])
            if not (0 <= x < 800 and 0 <= y < 480):
                raise ValueError('Tap is outside the 800x480 virtual LCD')
            duration = {'doubletap': 6, 'tap': 12, 'hold': 34}[command[0]]
            for _ in range(2 if command[0] == 'doubletap' else 1):
                for _ in range(duration):
                    self.pointer.put((x, y, True))
                self.pointer.put((x, y, False))
        else:
            raise ValueError('Expected menu, stop, usb attach, display MODE, source NAME down|up or touch coordinates')
        self.ui_commands.append(record)

    def poll_devices(self, cpu):
        super().poll_devices(cpu)
        if self.app_snapshots is not None:
            self.app_snapshots.poll(self.clock_ticks())
        if self.attach_marker is None:
            return
        ticks = self.clock_ticks()
        if self.usb_ready_ticks is None and self.attach_marker in self.uart.output:
            self.usb_ready_ticks = ticks
        if self.usb_ready_ticks is not None and ticks - self.usb_ready_ticks >= 2 * emulate_gd13my.TIMER_HZ:
            self.usb.controller.set_cable(True, high_speed=self.usb.high_speed)
            self.usb_attached_ticks = ticks
            self.attach_marker = None


def micom_stock_version(source):
    header = (source / 'MICOM.hdr').read_bytes()
    payload = (source / 'MICOM.spd.000').read_bytes()
    (_, _, image, entry, _), = read_members(header, payload)
    # Both the version metadata offset and the response handler were checked
    # in this specific image. Other downloads need their own source mapping.
    if (entry['name'] != 'micom' or
            sha256(image).hexdigest() != '5ef895ca4f0b576a3607384dcd3595948a4895e53a736dc361d6b6c39d68a3b8'):
        raise ValueError('Unverified GD13MY MICOM revision for the version response')
    return image[0x3660:0x3680].split(b'\0', 1)[0].ljust(32, b'\0')


def trace_native_checkpoints(run, data, checkpoints, *, inspect=None, context=None, progress=None, observer=None):
    image = pe(data)
    if image is None or image['machine'] not in ('0x1c0', '0x1c2') or image['image_base'] != '0x10000':
        raise ValueError('Native trace requires the original GD13MY ARM PE layout')
    text, = (section for section in image['sections'] if section['name'] == '.text')
    reports = {}

    def record(cpu, address, _size, expected):
        name, opcodes, device = expected
        if name in reports:
            return
        target = translate(cpu, address)
        if target and target.physical is not None and run.contains_ram(target.physical, len(opcodes)):
            if bytes(cpu.mem_read(target.physical, len(opcodes))) == opcodes:
                r0, r1 = cpu.reg_read(RM[0]), cpu.reg_read(RM[1])
                if device is not None and r1 != device:
                    return
                report = {'va': hex(address), 'ticks': run.clock_ticks(), 'r0': hex(r0), 'r1': hex(r1)}
                if inspect is not None and name == 'register_installer_request':
                    report['device_ids'] = inspect(cpu, r0)
                if context is not None:
                    report.update(context(cpu, name))
                reports[name] = report
                if observer is not None:
                    observer(name, report)
                if progress is not None:
                    with progress.open('a', encoding='utf-8') as stream:
                        print(json.dumps({'checkpoint': name, **report}), file=stream)

    for name, address, device in checkpoints:
        if address is None:
            address = 0x10000 + int(image['entry_rva'], 16)
        offset = address - 0x10000 - text['rva']
        if not 0 <= offset <= text['raw_size'] - 12:
            raise ValueError('Native checkpoint outside its executable section')
        start = text['raw_pointer'] + offset
        run.cpu.hook_add(UC_HOOK_CODE, record, (name, data[start:start + 12], device), begin=address, end=address)
    return reports


def trace_oem_installer(run, path):
    frame = getattr(run, 'output', None)

    def temp_context(cpu, name):
        def word(address):
            target = translate(cpu, address)
            if target and target.physical is not None and run.contains_ram(target.physical, 4):
                return int.from_bytes(cpu.mem_read(target.physical, 4), 'little')
            return None

        sp = cpu.reg_read(RM[13])
        result = cpu.reg_read(RM[0])
        if name == 'temp_space_result':
            if not result:
                return {'success': False}
            state = word(cpu.reg_read(RM[4]) + 4)
            low, high = word(sp + 12), word(sp + 16)
            return {'success': True, 'required_bytes': word(state + 36) if state else None,
                    'free_bytes': low | (high << 32) if low is not None and high is not None else None}
        if name == 'temp_memory_division_result' and result:
            return {'store_pages': word(sp), 'page_bytes': word(sp + 4), 'ram_pages': word(sp + 8)}
        if name == 'temp_resize_request':
            return {'requested_store_pages': result}
        return {}

    return trace_native_checkpoints(run, path.read_bytes(), (
        ('entry', None, None),
        ('find_ucomh_return', 0x24260, None),
        ('pre_init_message', 0x242c4, None),
        ('pre_init_message_return', 0x242c8, None),
        ('start_update_message', 0x24308, None),
        ('start_update_message_return', 0x2430c, None),
        ('model_gate', 0x1d71c, None),
        ('model_mismatch', 0x1d7b8, None),
        ('micom_version_query', 0x1d8e0, None),
        ('micom_version_read_return', 0x1d978, None),
        ('micom_version_payload', 0x1da28, None),
        ('manifest_crc_parent', 0x20af4, None),
        ('manifest_header_ok', 0x1f694, None),
        ('manifest_entries', 0x1f74c, None),
        ('manifest_file_loop', 0x1f780, None),
        ('file_crc_match', 0x1e5e8, None),
        ('file_crc_reject', 0x1e64c, None),
        ('files_verified', 0x1f79c, None),
        ('manifest_failure_status', 0x20b08, None),
        ('apply_common_return_one', 0x217d8, None),
        ('prepare_after_checks', 0x204cc, None),
        ('handoff_first_send', 0x20534, None),
        ('handoff_first_return', 0x20538, None),
        ('handoff_second_send', 0x20558, None),
        ('handoff_second_return', 0x2055c, None),
        ('handoff_kernel_ioctl', 0x20580, None),
        ('apply_after_marker', 0x20b8c, None),
        ('temp_space_result', 0x24934, None),
        ('temp_memory_division_result', 0x249a8, None),
        ('temp_resize_request', 0x249e8, None),
        ('temp_resize_result', 0x249ec, None),
        ('component_dispatch', 0x21124, None),
        ('app_format_decision', 0x143b0, None),
        ('app_force_format_call', 0x143e8, None),
        ('app_normal_format_test', 0x144a8, None),
        ('app_normal_format_enabled', 0x144ac, None),
        ('app_format_helper', 0x133e8, None),
        ('set_partition_attributes', 0x1edcc, None),
        ('app_header_md5_reject', 0x17b98, None),
        ('app_header_md5_ok', 0x17c10, None),
        ('app_member_dispatch', 0x1a010, None),
        ('component_cleanup', 0x21654, None),
        ('marker_delete_return', 0x2166c, None),
        ('apply_completion_status', 0x217b8, None),
    ), context=temp_context, progress=frame.with_suffix('.checkpoints.jsonl') if frame is not None else None,
        observer=run.app_snapshots.checkpoint if getattr(run, 'app_snapshots', None) else None)


def trace_oem_ucomh(run, disk):
    with PyFatFS(str(disk), offset=PARTITION_OFFSET, read_only=True) as fs:
        data = fs.readbytes('/Application/uComH_New.exe')

    def device_ids(cpu, state):
        def read_word(address):
            target = translate(cpu, address)
            if target and target.physical is not None and run.contains_ram(target.physical, 4):
                return int.from_bytes(cpu.mem_read(target.physical, 4), 'little')
            return None

        count, table = read_word(state + 0xd8), read_word(state + 0xe0)
        if count is None or count > 128 or (count and not table):
            return None
        entries = [read_word(table + 4 * index) for index in range(count)]
        return [read_word(entry) if entry else None for entry in entries]

    return trace_native_checkpoints(run, data, (
        ('copy_installer_from_usb', 0x1aa20, None),
        ('resume_usb_directory_attrs', 0x162ac, None),
        ('resume_usb_copy_return', 0x162cc, None),
        ('resume_temp_launch', 0x16330, None),
        ('resume_fault', 0x16354, None),
        ('usb_update_request', 0x1da5c, None),
        ('start_ready_upgrade_app', 0x1396c, None),
        ('start_upgrade_app', 0x19bb8, None),
        ('add_installer_device', 0x15c00, 0xe4),
        ('register_installer_request', 0x18104, 0xe4),
        ('register_installer_standby_failed', 0x18df4, 0xe4),
    ), inspect=device_ids)


def sector_ranges(sectors):
    ranges = []
    for lba in sorted(sectors):
        if ranges and lba == ranges[-1][1] + 1:
            ranges[-1][1] = lba
        else:
            ranges.append([lba, lba])
    return ranges


def installer_stage_passed(stage, report):
    trace = report['native_installer']
    if report['stop'] != 'guest_stopped' or {
            'file_crc_reject', 'manifest_failure_status', 'model_mismatch', 'app_header_md5_reject'} & trace.keys():
        return False
    # moviDisk can reject a write before it reaches the emulated MMC counters.
    if report.get('disk_write_errors') or any(
            '[DoDiskWrite] Disk write error' in line or '[DoDiskWrite] Write failed!' in line
            for line in report.get('serial', ())):
        return False
    writes = report['media']['write_outcomes']
    if (not writes.get('completed') or writes.get('started') != writes['completed']
            or writes.keys() - {'started', 'completed'}):
        return False
    if stage == 'prepared':
        return ({'files_verified', 'prepare_after_checks', 'handoff_second_send'} <= trace.keys()
                and trace.get('handoff_first_return', {}).get('r0') == '0x1'
                and trace.get('handoff_second_return', {}).get('r0') == '0x1')
    if 'app_header_md5_ok' not in trace:
        return False
    if stage == 'app-started':
        return ('app_member_dispatch' in trace and 'apply_completion_status' not in trace
                and 'marker_delete_return' not in trace)
    return (stage == 'applied' and {'app_member_dispatch', 'apply_completion_status'} <= trace.keys()
            and trace.get('apply_common_return_one', {}).get('r0') == '0x1'
            and trace.get('marker_delete_return', {}).get('r0') == '0x1')


def iter_partition_journal(path, first, last):
    """Read a sorted RAM journal limited to one existing MBR partition."""
    previous = first - 1
    with path.open('rb') as source:
        for record in iter(lambda: source.read(516), b''):
            if len(record) != 516:
                raise ValueError('Truncated RAM journal sector')
            lba, = unpack_from('<I', record)
            if not previous < lba <= last:
                raise ValueError('RAM journal sector is duplicated, unordered or outside its allowed range')
            yield lba, record[4:]
            previous = lba


def read_partition_journal(path, first, last):
    return dict(iter_partition_journal(path, first, last))


def read_recovery_journal(path, mbr, media_sectors):
    """Read a recovery journal limited to the MBR entry and original DiskA."""
    return dict(iter_recovery_journal(path, mbr, media_sectors))


def read_recovery_series(paths, mbr, media_sectors):
    """Validate each emergency result against the preceding partition table."""
    combined = {}
    for path in paths:
        records = read_recovery_journal(path, mbr, media_sectors)
        mbr = records[DISK_START_LBA]
        combined.update(records)
    return combined, mbr


def _check_partition_ranges(partitions, media_sectors=None):
    """Reject ambiguous ownership before allowing any journal replay."""
    previous = DISK_START_LBA
    for first, last in sorted(entry['lba'] for entry in partitions):
        if first <= previous or last < first:
            raise ValueError('Partition range is invalid or overlaps another partition or MBR')
        if media_sectors is not None and last >= DISK_START_LBA + media_sectors:
            raise ValueError('Partition extends past the end of the image')
        previous = last


def iter_recovery_journal(path, mbr, media_sectors):
    if len(mbr) != 512 or mbr[510:] != b'\x55\xaa':
        raise ValueError('Invalid recovery source MBR')
    start, count = unpack_from('<II', mbr, 454)
    if not (0 < start <= start + count - 1 < media_sectors):
        raise ValueError('The recovery source requires a valid DiskA partition')
    _check_partition_ranges(disk_partition_ranges(mbr), media_sectors)
    entries = iter_partition_journal(path, DISK_START_LBA, DISK_START_LBA + start + count - 1)
    first, recovered = next(entries, (None, b''))
    if first != DISK_START_LBA or recovered[:446] != mbr[:446] or recovered[462:] != mbr[462:]:
        raise ValueError('The recovery journal must preserve the rest of the MBR')
    new_start, new_count = unpack_from('<II', recovered, 454)
    # The stock installer can consume the empty leading gap of the original
    # 256 MiB PC DiskA layout. Allow only the observed .061 TFAT16 relocation.
    relocated = (mbr[450], start, count, recovered[450], new_start, new_count) == (
        0x0c, 2048, 524288, 0x06, 1, 524287)
    if not relocated and not (start <= new_start <= new_start + new_count - 1 < start + count):
        raise ValueError('Recovered DiskA is outside the original partition')
    _check_partition_ranges(disk_partition_ranges(recovered), media_sectors)
    lower = DISK_START_LBA + new_start
    upper = lower + new_count - 1
    yield first, recovered
    for sector, data in entries:
        if not lower <= sector <= upper:
            raise ValueError('The recovery journal contains a write outside DiskA')
        yield sector, data


def read_update_journal(path, partitions):
    """Read normal OEM update writes limited to APP and settings on the booted layout."""
    _check_partition_ranges(partitions)
    allowed = [entry['lba'] for entry in partitions if entry['index'] in (0, 2)]
    if not allowed:
        raise ValueError('An update journal requires DiskA or DiskA3')
    sectors = read_partition_journal(path, min(low for low, _ in allowed), max(high for _, high in allowed))
    if any(not any(low <= lba <= high for low, high in allowed) for lba in sectors):
        raise ValueError('The update journal contains a write outside DiskA and DiskA3')
    return sectors


def disk_partition_ranges(mbr):
    partitions = []
    for index in range(4):
        start, size = unpack_from('<II', mbr, 454 + 16 * index)
        if size:
            first = DISK_START_LBA + start
            partitions.append({'index': index, 'lba': [first, first + size - 1]})
    return partitions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disk', type=Path, help='Compact DiskA overlay; omit for a stock cold boot or external recovery from one full image')
    parser.add_argument('--media', required=True, type=Path, help='Full internal media source')
    media_arg = parser.add_mutually_exclusive_group(required=True)
    media_arg.add_argument('--usb-disk', type=Path, help='Read-only official update media image')
    media_arg.add_argument('--without-usb', action='store_true', help='Cold boot a replayed disk with no USB controller')
    parser.add_argument('--recovery-preflight', type=Path,
                        help='Verify the pinned .061 rescue manifest before starting a forced PC recovery')
    parser.add_argument('--staged-usb', type=Path, help='Serve the verified USB subdirectory from this local bundle')
    parser.add_argument('--compiler', type=Path, help='ARM GNU compiler for the isolated launch probe')
    launch_arg = parser.add_mutually_exclusive_group()
    launch_arg.add_argument('--stock-launcher', action='store_true', help='Boot with the stock DiskA applications')
    launch_arg.add_argument('--probe-with-stock-handler', action='store_true',
                            help='Replace only SAFPlayer in a disposable DiskA to probe while stock UComH runs')
    parser.add_argument('--shell-profile-probe', action='store_true',
                        help='Add a separate TFAT16 registry probe to the virtual USB for manual WinCE shell launch')
    parser.add_argument('--seconds', default=140, type=int, metavar='1..3600')
    parser.add_argument('--settings-journal', type=Path,
                        help='Seed DiskA3 sectors from a prior boot without copying the internal media')
    parser.add_argument('--recovery-journal', type=Path, action='append', default=[],
                        help='Replay an MBR and DiskA recovery journal in chronological order')
    parser.add_argument('--update-journal', type=Path, action='append', default=[],
                        help='Seed an OEM update RAM journal on the input DiskA, in chronological order')
    parser.add_argument('--ram-journal', type=Path,
                        help='Save final volatile sectors as little-endian LBA32 plus 512 bytes each')
    parser.add_argument('--snapshot-app', type=Path,
                        help='Save partial APP and pre-marker-removal RAM journals in a new directory')
    parser.add_argument('--virtual-recovery-input', action='store_true',
                        help='Hold GPIO1 DATAIN bit 2 high on the disposable WinCE board')
    parser.add_argument('--boot-clock-mhz', default=64, type=float, help='Virtual CPU rate (64 MHz reaches DiskB)')
    parser.add_argument('--frame', type=Path, help='Save the final guest LCD frame to a new PNG')
    parser.add_argument('--trace-installer', type=Path, help='Trace selected native instructions using the original install.exe')
    parser.add_argument('--trace-ucomh', action='store_true', help='Observe stock system manager update and registration')
    parser.add_argument('--trace-autostartup', action='store_true', help='Observe the ROM loader and ShellExecute edges')
    parser.add_argument('--calibrate', action='store_true', help='Replay stock touchscreen calibration through virtual input')
    panel_arg = parser.add_mutually_exclusive_group()
    panel_arg.add_argument('--ui-control', type=Path,
                           help='Replay menu, display MODE, source NAME down|up or tap/hold/doubletap X Y')
    panel_arg.add_argument('--ui-replay', type=Path, help='Replay panel commands at guest ticks from a previous OEM report')
    parser.add_argument('--stop-after', choices=('prepared', 'app-started', 'applied'),
                        help='Save the RAM journal after the selected native installer checkpoint')
    parser.add_argument('--assist-navigation', action='store_true',
                        help='Use the existing .061 navigation boot assist before exercising the OEM UI')
    parser.add_argument('--software-gl-app', type=Path, help='Use the existing WinCE GLES model for the stock navigation PE')
    parser.add_argument('--micom-stock-dir', type=Path, help='Use the verified stock GD13MY MICOM package for version replies')
    attach_arg = parser.add_mutually_exclusive_group()
    attach_arg.add_argument('--attach-after-calibration', dest='attach_marker', action='store_const',
                            const='Calib file write BuffLen',
                            help='Insert virtual USB media after WinCE saves touch calibration')
    attach_arg.add_argument('--attach-after-registration', dest='attach_marker', action='store_const',
                            const='Complete register process -- PATH_Av in CStateStandBy',
                            help='Insert virtual USB media after the stock system manager registers the AV path')
    attach_arg.add_argument('--attach-with-panel', action='store_true',
                            help='Keep USB detached until the panel script sends usb attach')
    writes_arg = parser.add_mutually_exclusive_group()
    writes_arg.add_argument('--volatile-writes', action='store_true', help='Permit internal MMC writes only in RAM')
    writes_arg.add_argument('--volatile-partition', type=int, choices=range(4),
                            help='Permit RAM-only writes in one internal MBR partition')
    parser.add_argument('--staged-usb-32k', action='store_true',
                        help='Use a read-only FAT32 32 KiB virtual layout for --staged-usb')
    args = parser.parse_args()
    if not 1 <= args.seconds <= 3600:
        parser.error('--seconds must be between 1 and 3600')
    if not 0.5 <= args.boot_clock_mhz <= 64:
        parser.error('Choose a virtual boot rate from 0.5 to 64 MHz')
    if args.frame and args.frame.exists():
        parser.error('--frame requires a new output path')
    if args.ram_journal and (args.ram_journal.exists() or
                             not (args.volatile_writes or args.volatile_partition is not None)):
        parser.error('--ram-journal requires a new output file and volatile writes')
    if args.snapshot_app and (args.snapshot_app.exists() or args.stop_after != 'applied'
                              or not (args.volatile_writes or args.volatile_partition is not None)):
        parser.error('--snapshot-app requires a new folder, volatile writes and --stop-after applied')
    if args.calibrate and not args.frame:
        parser.error('--calibrate requires --frame for its serial log and final screen')
    if args.staged_usb and (not args.usb_disk or args.shell_profile_probe):
        parser.error('--staged-usb requires a base FAT --usb-disk and cannot add a shell probe')
    if args.staged_usb_32k and not args.staged_usb:
        parser.error('--staged-usb-32k requires --staged-usb')
    if args.attach_marker and not args.calibrate:
        parser.error('Delayed attachment requires --calibrate')
    if args.attach_with_panel and not (args.usb_disk and args.ui_control and args.calibrate):
        parser.error('Panel attachment requires --usb-disk, --calibrate and --ui-control')
    if args.virtual_recovery_input and not (args.calibrate and args.stock_launcher):
        parser.error('--virtual-recovery-input requires --calibrate and --stock-launcher')
    if args.recovery_preflight and (not (args.usb_disk and args.virtual_recovery_input and args.micom_stock_dir
                                         and args.volatile_writes)
                                    or args.staged_usb or args.shell_profile_probe):
        parser.error('--recovery-preflight requires an unmodified rescue image and volatile forced recovery')
    if (args.ui_control or args.ui_replay or args.assist_navigation or args.software_gl_app) and not (args.calibrate and args.stock_launcher):
        parser.error('UI control and navigation boot assist require --calibrate and --stock-launcher')
    if args.stop_after and not (args.calibrate and args.trace_installer):
        parser.error('--stop-after requires --calibrate and --trace-installer')
    if args.without_usb and (not (args.stock_launcher and args.calibrate and args.software_gl_app)
                             or args.attach_marker or args.stop_after):
        parser.error('--without-usb requires a stock calibrated cold boot with the stock GLES model')
    if args.disk is None and (not args.stock_launcher or args.trace_ucomh):
        parser.error('--disk is required without a full-media stock boot or with compact DiskA tracing')
    if args.recovery_journal and not (args.stock_launcher and args.calibrate):
        parser.error('--recovery-journal requires a calibrated stock boot with the original recovery backing')
    if args.recovery_journal and args.without_usb and (args.ui_control or args.ui_replay):
        parser.error('The recovery cold boot automatically verifies the stock menu')
    if args.update_journal and (not (args.stock_launcher and args.calibrate) or args.virtual_recovery_input):
        parser.error('--update-journal requires a calibrated stock boot outside emergency mode')
    if args.shell_profile_probe and (not (args.usb_disk and args.stock_launcher and args.calibrate and args.compiler)
                                     or (args.virtual_recovery_input and not args.attach_with_panel)):
        parser.error('--shell-profile-probe requires external USB, --stock-launcher, --calibrate and --compiler')
    ui_replay = ()
    if args.ui_replay:
        try:
            ui_replay = json.loads(args.ui_replay.read_bytes())['ui_commands']
            ticks = [event['ticks'] for event in ui_replay]
            if (not ticks or any(type(tick) is not int or tick < 0 for tick in ticks)
                    or any(first >= second for first, second in zip(ticks, ticks[1:]))
                    or any(not isinstance(event['command'], list) for event in ui_replay)):
                raise ValueError('Expected ordered guest ticks and panel command lists')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            parser.error(f'Invalid --ui-replay report: {exc}')
    if args.micom_stock_dir and not args.calibrate:
        parser.error('--micom-stock-dir requires the calibrated WinCE bench')
    if not args.stock_launcher and args.compiler is None:
        parser.error('--compiler is required for the isolated launch probe')
    micom_version = micom_stock_version(args.micom_stock_dir) if args.micom_stock_dir else None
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
        app_source = disk.open('rb') if disk else nullcontext()
        if args.recovery_preflight:
            from gd13my_recovery_preflight import locked_image, verify_recovery_image

            usb_source = locked_image(args.usb_disk)
        else:
            usb_source = args.usb_disk.open('rb') if args.usb_disk else nullcontext()
        with (app_source as app, args.media.open('rb') as media, usb_source as removable, ExitStack() as mappings):
            preflight = None
            if args.recovery_preflight:
                preflight, removable = verify_recovery_image(removable, args.recovery_preflight, ROM_PATH)
            mbr = media.read(512)
            end = DISK_START_LBA + args.media.stat().st_size // 512
            recovery_seed = {}
            if args.recovery_journal:
                try:
                    recovery_seed, mbr = read_recovery_series(args.recovery_journal, mbr, end - DISK_START_LBA)
                except (OSError, ValueError) as error:
                    parser.error(str(error))
            partitions = disk_partition_ranges(mbr)
            backing = AppPartitionOverlay(media, app) if app is not None else media
            writes = (0, end) if args.volatile_writes else None
            if args.volatile_partition is not None:
                partition = next((entry for entry in partitions if entry['index'] == args.volatile_partition), None)
                if mbr[510:] != b'\x55\xaa' or partition is None or partition['lba'][1] >= end:
                    parser.error('Selected MBR partition must exist within the internal image')
                first, last = partition['lba']
                writes = (first, last + 1)
            card = ReadOnlyHsMmc(backing, first_lba=DISK_START_LBA, writable_lbas=writes)
            if args.settings_journal:
                settings = next((entry for entry in partitions if entry['index'] == 2), None)
                if mbr[510:] != b'\x55\xaa' or settings is None or settings['lba'][1] >= end:
                    parser.error('The settings journal requires a valid DiskA3 partition')
                card.initial_sectors = read_partition_journal(args.settings_journal, *settings['lba'])
            recovery_seed_count = len(recovery_seed)
            settings_seed_count = len(card.initial_sectors)
            card.initial_sectors.update(recovery_seed)
            update_seed_count = 0
            try:
                for journal in args.update_journal:
                    records = read_update_journal(journal, partitions)
                    update_seed_count += len(records)
                    card.initial_sectors.update(records)
            except (OSError, ValueError) as error:
                parser.error(str(error))
            shell_probe = None
            staged = None
            if args.staged_usb_32k:
                from gd13my_usb_32k import staged_usb_32k

                removable, staged = staged_usb_32k(removable, args.staged_usb, mappings)
            elif args.staged_usb:
                from gd13my_shell_recovery_usb import staged_usb

                removable, staged = staged_usb(removable, args.staged_usb)
            if args.shell_profile_probe:
                from gd13my_shell_recovery_usb import shell_probe_usb

                removable, shell_probe = shell_probe_usb(removable, args.compiler.resolve(strict=True), work)
            usb = ReadOnlyUsbStorage(removable) if removable is not None else None
            image = ROM_PATH.read_bytes()
            if args.calibrate:
                run = OemMediaRun(image, card, usb, args.frame,
                                  attach_marker=args.attach_marker.encode() if args.attach_marker else None,
                                  ui_control=args.ui_control, assist_navigation=args.assist_navigation,
                                  micom_version=micom_version, virtual_recovery_input=args.virtual_recovery_input,
                                  attach_with_panel=args.attach_with_panel)
                if args.without_usb and not (args.ui_control or ui_replay):
                    run.stock_menu = {}
                if args.snapshot_app:
                    args.snapshot_app.mkdir()
                    run.app_snapshots = AppSnapshots(args.snapshot_app, card)
            else:
                run = KernelRun(image, 'gd13my', 'boot', card=card, guest_exceptions=True,
                                virtual_timer=True, timer_irq=True, boot_trace=True, musb=usb.controller,
                                display=args.frame is not None)
            if usb is not None and not (args.attach_marker or args.attach_with_panel):
                usb.attach_on_stock_startup(run.cpu)
            installer_trace = trace_oem_installer(run, args.trace_installer) if args.trace_installer else None
            ucomh_trace = trace_oem_ucomh(run, args.disk) if args.trace_ucomh else None
            startup_trace = None
            if args.trace_autostartup:
                from verify_gd13my_oem_recovery import trace_stock_startup

                startup_trace = trace_stock_startup(run)
            renderer = None
            if args.software_gl_app:
                from gd13my_software_gl import GuestGL

                renderer = run.stock_renderer = GuestGL(run, args.software_gl_app)
            navi_trace = None
            if args.stop_after:
                checkpoint, settle = {
                    'prepared': ('handoff_second_send', 3_000_000),
                    'app-started': ('app_member_dispatch', 250_000),
                    'applied': ('apply_completion_status', 1_000_000),
                }[args.stop_after]
                run.stop_at_installer = installer_trace, checkpoint, settle
            if args.ui_control or ui_replay:
                run.ui_replay = ui_replay
            if (args.ui_control or ui_replay) and (args.disk or args.software_gl_app):
                if args.disk:
                    with PyFatFS(str(args.disk), offset=PARTITION_OFFSET, read_only=True) as fs:
                        navi, = (path for path in fs.walk.files('/Application')
                                 if path.casefold() == '/application/navi/gddnavi.exe')
                        navi_image = fs.readbytes(navi)
                else:
                    navi_image = args.software_gl_app.read_bytes()
                navi_trace = trace_native_checkpoints(run, navi_image, (
                    ('prepare_update_event', 0xe2454, None),
                    ('confirm_update_event', 0xe24d8, None),
                ))
            try:
                report = run.run_window(args.seconds) if args.calibrate else run.run(instructions=0, seconds=args.seconds)
            finally:
                if renderer is not None:
                    renderer.close()
            report['disk_write_errors'] = run.uart.disk_write_errors
            if installer_trace is not None:
                report['native_installer'] = installer_trace
            if args.snapshot_app:
                report['app_snapshots'] = run.app_snapshots.reports
            if ucomh_trace is not None:
                report['native_ucomh'] = ucomh_trace
            if startup_trace is not None:
                report['native_autostartup'] = startup_trace
            if navi_trace is not None:
                report['native_navigation'] = navi_trace
            if shell_probe is not None:
                report['shell_profile_usb'] = shell_probe
            if staged is not None:
                report['staged_usb'] = staged
            if args.calibrate:
                report['virtual_recovery_input'] = args.virtual_recovery_input
                report['calibration_contacts'] = sorted(run.calibration_points)
                report['usb_attached_ticks'] = run.usb_attached_ticks
                report['usb_attach_marker'] = args.attach_marker
                report['ui_commands'] = run.ui_commands
                if args.without_usb:
                    report['stock_menu'] = run.stock_menu
                report['touch_samples_consumed'] = run.touch.consumed
                report['recent_micom_requests'] = list(run.micom.exchanges)
                if run.micom.version is not None:
                    report['emulated_micom_version'] = run.micom.version.rstrip(b'\0').decode('ascii')
            if args.frame:
                report['frame'] = run.capture_frame(args.frame)
            for partition in partitions:
                first, last = partition['lba']
                partition['overlay_sectors'] = sum(first <= lba <= last for lba in card.overlay)
            if args.ram_journal:
                save_volatile_journal(args.ram_journal, card.overlay)
            if preflight is not None:
                report['recovery_preflight'] = preflight
            report.update(usb_storage=usb.report() if usb else None, write_scope='volatile' if writes else 'read-only',
                          writable_lbas=writes,
                          settings_seed_sectors=settings_seed_count, update_seed_sectors=update_seed_count,
                          recovery_seed_sectors=recovery_seed_count,
                          stock_launcher=args.stock_launcher, compact_diska=args.disk is not None,
                          probe_with_stock_handler=args.probe_with_stock_handler,
                          overlay_lba_ranges=sector_ranges(card.overlay),
                          internal_partitions=partitions)
    if args.stop_after:
        report['requested_stage'] = args.stop_after
        report['requested_stage_passed'] = installer_stage_passed(args.stop_after, report)
    if args.recovery_journal and args.without_usb:
        report['recovery_cold_boot_passed'] = bool(
            report['stop'] == 'guest_stopped' and report['usb_storage'] is None
            and 'menu_rendered' in report['stock_menu']
            and b'Run \\DiskA\\Application\\UComH_New.EXE' in run.uart.output)
    print(json.dumps(report, indent=2))
    return 0 if report.get('requested_stage_passed', True) and report.get('recovery_cold_boot_passed', True) else 1


if __name__ == '__main__':
    raise SystemExit(main())
