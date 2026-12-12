"""Run stock AutoStartUp branches against faulted, disposable DiskA copies."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
from struct import unpack
from tempfile import TemporaryDirectory

import pefile
from pyfatfs.PyFatFS import PyFatFS
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP

from build_gd13my_app_archive import stock_members
from build_gd13my_diska import PARTITION_OFFSET, ROOT, build_image
from emulate_gd13my import ROM_PATH
from inspect_ce import inspect_rom, module_headers

BASE, STACK = 0x10000, 0x800000
APP = '/Application/uComH_New.exe'
STAGED = '/Application/uComH_New.up'
MARKER = '/install.a'


def startup_image(rom_path):
    rom, read = inspect_rom(rom_path.read_bytes(), include_reader=True)
    row, = (row for row in rom['contents'] if row['name'].casefold() == 'autostartup.exe')
    e32, _, sections = module_headers(row, read)
    image = bytearray(0x5000)
    for size, rva, stored, va, _, flags, _ in sections:
        if flags & 0x2000:
            raise ValueError('Expected uncompressed AutoStartUp ROM sections')
        data, _ = read(va, min(size, stored))
        image[rva:rva + len(data)] = data
    assert e32[4:12] == b'\x60\x21\x00\x00\x00\x00\x01\x00'
    return image


def launch(image, filesystem, *, loader_error=0, move_error=False, forced=False, removable=False,
           writable_marker=False, protection_error=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, len(image))
    cpu.mem_write(BASE, bytes(image))
    cpu.mem_map(STACK, 0x4000)
    cpu.reg_write(UC_ARM_REG_SP, STACK + 0x3000)
    calls = []
    error = 2
    names = {name.casefold(): name for name in filesystem.walk.files('/')}
    partitions = {}

    def wide(address):
        data = cpu.mem_read(address, 240)
        end = next((i for i in range(0, len(data) - 1, 2) if data[i:i+2] == b'\0\0'), len(data))
        return data[:end].decode('utf-16-le')

    def disk_path(path):
        drive, _, relative = path.replace('\\', '/').lstrip('/').partition('/')
        assert drive.casefold() == 'diska', path
        return '/' + relative

    def read_word(address):
        return unpack('<I', cpu.mem_read(address, 4))[0]

    def hook(_, pc, _size, _data):
        nonlocal error
        a, b = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1))
        result = 1
        if pc == 0x11FE0:
            path = disk_path(wide(a))
            exists = path.casefold() in names
            calls.append(['open', path, exists])
            result = 7 if exists else 0xFFFFFFFF
            error = 0 if exists else 2
        elif pc == 0x12030:
            path = disk_path(wide(a))
            actual = names.pop(path.casefold(), None)
            result = int(actual is not None)
            if actual:
                filesystem.remove(actual)
            error = 0 if result else 2
            calls.append(['delete', path, bool(result)])
        elif pc == 0x12020:
            source, destination = disk_path(wide(a)), disk_path(wide(b))
            result = int(not move_error)
            if result:
                filesystem.move(names.pop(source.casefold()), destination)
                names[destination.casefold()] = destination
            error = 0 if result else 5
            calls.append(['move', source, destination, bool(result)])
        elif pc == 0x120A0:
            path = disk_path(wide(a))
            actual = names.get(path.casefold())
            if actual is None:
                error = 2
            elif filesystem.readbytes(actual)[:2] != b'MZ':
                error = 193
            else:
                error = loader_error
            result = int(not error)
            calls.append(['create_process', path, error])
        elif pc == 0x120C0:
            source, destination = wide(a), wide(b)
            result = int(removable and source.casefold().startswith('\\diskb\\'))
            calls.append(['copy_recovery', source, destination, bool(result)])
            error = 0 if result else 2
        elif pc == 0x120B0:
            calls.append(['shell_execute', wide(read_word(a + 0x10))])
        elif pc == 0x12040:
            result = error
        elif pc == 0x12090:
            assert wide(a).casefold().endswith('writable.cgf')
            result = 0x80 if writable_marker else 0xFFFFFFFF
        elif pc == 0x12080:
            calls.append(['open_store_double', wide(a)])
            result = 51
        elif pc == 0x12070:
            assert a == 51
            result = 52 + len(partitions)
            partitions[result] = wide(b)
        elif pc == 0x12060:
            assert a in partitions
            cpu.mem_write(b + 0x120, b'\x10\x00\x00\x00')
        elif pc == 0x12050:
            result = int(not protection_error or a != 52)
            calls.append(['protect_partition_double', partitions[a], b, bool(result)])
        elif pc == 0x11894:
            result = int(forced)
        elif pc == 0x11958:
            result = 1  # Calibration already complete.
        elif pc == 0x12430:
            length = cpu.reg_read(UC_ARM_REG_R2)
            cpu.mem_write(a, bytes(length))
        elif pc == 0x11F74:
            cpu.emu_stop()
            return
        elif pc not in (0x11FD0, 0x11FB0, 0x120D0, 0x12250):
            return
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x11CF8, 0, count=1000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x11F74
    return calls


def inventory(fs):
    return {name.casefold(): sha256(fs.readbytes(name)).hexdigest() for name in fs.walk.files('/')}


def recovery_launcher(exe, *, removable=False, internal=False, retained_temp=False):
    """Model copy and launch separately. Never assume a failed copy cleared Temp."""
    data = exe.read_bytes()
    assert sha256(data).hexdigest() == '3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770'
    pe = pefile.PE(data=data)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, pe.OPTIONAL_HEADER.SizeOfImage)
    cpu.mem_write(BASE, pe.get_memory_mapped_image())
    cpu.mem_map(STACK, 0x4000)
    cpu.reg_write(UC_ARM_REG_SP, STACK + 0x3000)
    calls = []
    copied = False

    def wide(address):
        value = cpu.mem_read(address, 160)
        end = next(i for i in range(0, len(value) - 1, 2) if value[i:i+2] == b'\0\0')
        return value[:end].decode('utf-16-le')

    def hook(_, pc, _size, _data):
        nonlocal copied
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        value = 1
        if pc == 0x11744:
            calls.append(['open_device_double', wide(a)])
            value = 52
        elif pc == 0x11714:
            calls.append(['write_device_double', c])
        elif pc == 0x116E4:
            source, destination = wide(a), wide(b)
            copied = removable if len([row for row in calls if row[0] == 'copy']) == 0 else internal
            calls.append(['copy', source, destination, copied])
            value = int(copied)
        elif pc == 0x116D4:
            file, command = unpack('<II', cpu.mem_read(a + 0x10, 8))
            name = wide(file)
            calls.append(['shell_execute', name, wide(command) if command else ''])
            value = int(name.casefold().endswith('explorer.exe') or
                        (name.casefold() == r'\temp\install.exe' and (copied or retained_temp)))
        elif pc == 0x11B84:
            cpu.mem_write(a, bytes(c))
        elif pc == 0x114F8:
            cpu.emu_stop()
            return
        elif pc not in (0x11704, 0x116F4, 0x11734, 0x11724, 0x116C4):
            return
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x1137C, 0, count=500)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x114F8
    return calls


def run_case(base, work, image, scenario):
    clone = work / 'disk.img'
    shutil.copyfile(base, clone)
    with PyFatFS(str(clone), offset=PARTITION_OFFSET, preserve_case=True) as fs:
        paths = {name.casefold(): name for name in fs.walk.files('/')}
        app = paths[APP.casefold()]
        if scenario == 'empty_application_tree':
            fs.removetree('/Application')
        if scenario in ('incomplete_install', 'missing_loader'):
            fs.remove(app)
        if scenario in ('incomplete_install', 'staged_loader', 'staged_move_failure'):
            fs.writebytes(MARKER, b'')
        if scenario in ('staged_loader', 'staged_move_failure'):
            fs.writebytes(STAGED, fs.readbytes(app))
        if scenario == 'damaged_loader':
            fs.remove(app)
            fs.writebytes(app, b'bad loader')
        if scenario == 'empty_application_tree':
            calls = {label: launch(image, fs, forced=forced, removable=removable)
                     for label, forced, removable in (('normal', False, False), ('forced_without_media', True, False),
                                                      ('forced_with_media', True, True))}
        else:
            calls = launch(image, fs, loader_error=126 if scenario == 'loader_dependency_error' else 0,
                           move_error=scenario == 'staged_move_failure',
                           writable_marker=scenario == 'writable_marker_present',
                           protection_error=scenario == 'protection_reapply_error')

    return calls


def trace_stock_startup(run):
    """Observe the ROM startup API edges without changing guest state."""
    from gd13my_arm import translate, word
    from gd13my_trace import guest_wide_string

    sites = {0x11d10: 'recovery_input_return', 0x11de8: 'recovery_shell_open',
             0x11dec: 'recovery_shell_return',
             0x11ee8: 'loader_create', 0x11eec: 'loader_create_return',
             0x11f60: 'fallback_shell_open', 0x11f64: 'fallback_shell_return'}
    events = {}

    def capture(cpu, pc, _size, name):
        mapping = translate(cpu, pc)
        if not mapping or mapping.physical != 0x80D47000 + pc - 0x11000:
            return
        r0 = cpu.reg_read(UC_ARM_REG_R0)
        event = {'ticks': run.clock_ticks(), 'r0': r0}
        if name.endswith('_shell_open'):
            field = translate(cpu, r0 + 0x10)
            if field and field.physical is not None:
                event['path'] = guest_wide_string(cpu, word(cpu, field.physical), run.contains_ram)
        elif name == 'loader_create':
            event['path'] = guest_wide_string(cpu, r0, run.contains_ram)
        events[name] = event

    for pc, name in sites.items():
        run.cpu.hook_add(UC_HOOK_CODE, capture, name, begin=pc, end=pc)
    return events


def wince_missing_loader(disk, media, rom_path):
    from emulate_gd13my import KernelRun
    from gd13my_arm import translate, word
    from gd13my_mmio import ReadOnlyHsMmc
    from gd13my_trace import guest_wide_string
    from view_gd13my import AppPartitionOverlay, DISK_START_LBA

    shell = {}
    with TemporaryDirectory(dir=ROOT / 'build') as work:
        clone = Path(work) / 'missing-loader.img'
        shutil.copyfile(disk, clone)
        with PyFatFS(str(clone), offset=PARTITION_OFFSET, preserve_case=True) as fs:
            fs.remove(next(name for name in fs.walk.files('/') if name.casefold() == APP.casefold()))
        with clone.open('rb') as faulted, media.open('rb') as full:
            card = ReadOnlyHsMmc(AppPartitionOverlay(full, faulted), first_lba=DISK_START_LBA)
            run = KernelRun(rom_path.read_bytes(), 'gd13my', 'boot', card=card, guest_exceptions=True,
                            virtual_timer=True, timer_irq=True, boot_trace=True)

            def capture(cpu, pc, _size, _data):
                mapping = translate(cpu, pc)
                if not mapping or mapping.physical != 0x80D47000 + pc - 0x11000:
                    return
                r0 = cpu.reg_read(UC_ARM_REG_R0)
                if pc == 0x11F60:
                    field = translate(cpu, r0 + 0x10)
                    if field and field.physical is not None:
                        shell['path'] = guest_wide_string(cpu, word(cpu, field.physical), run.contains_ram)
                else:
                    shell['return'] = r0
                    cpu.emu_stop()

            for pc in (0x11F60, 0x11F64):
                run.cpu.hook_add(UC_HOOK_CODE, capture, begin=pc, end=pc)
            report = run.run(instructions=0, seconds=60)
            errors = [line for line in run.uart.output.decode(errors='replace').splitlines() if 'Not Exec' in line]
            return {'shell': shell, 'stop_pc': report['pc'], 'loader_errors': errors[-10:],
                    'write_commands': {str(n): card.commands[n] for n in (24, 25)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disk', required=True, type=Path)
    parser.add_argument('--restore-app', required=True, type=Path)
    parser.add_argument('--rom', default=ROM_PATH, type=Path)
    parser.add_argument('--recovery', required=True, type=Path, help='Original AVNRecovery.exe')
    parser.add_argument('--wince-media', type=Path, help='Also boot the ROM with a read-only missing-loader copy')
    args = parser.parse_args()
    image = startup_image(args.rom)
    members = stock_members((args.restore_app / 'APP.hdr').read_bytes(), (args.restore_app / 'APP.spd.000').read_bytes())
    expected = {name.casefold(): sha256(data).hexdigest() for name, data in members.items()}
    scenarios = ('before_install', 'empty_application_tree', 'incomplete_install', 'missing_loader', 'damaged_loader',
                 'loader_dependency_error', 'started_but_unresponsive', 'staged_loader', 'staged_move_failure',
                 'writable_marker_present', 'protection_reapply_error')
    reports = {}
    for scenario in scenarios:
        with TemporaryDirectory(dir=ROOT / 'build') as work:
            try:
                reports[scenario] = run_case(args.disk, Path(work), image, scenario)
            except Exception as error:
                raise RuntimeError(f'Recovery fixture failed at {scenario}') from error
    assert reports['before_install'] == reports['started_but_unresponsive']
    explorer = ['shell_execute', r'\Windows\explorer.exe']
    for name, error in (('incomplete_install', 2), ('missing_loader', 2),
                        ('damaged_loader', 193), ('loader_dependency_error', 126), ('staged_move_failure', 2)):
        assert reports[name][-2] == ['create_process', '/Application/UComH_New.EXE', error]
        assert reports[name][-1] == explorer
    assert [row[0] for row in reports['staged_loader']][-3:] == ['delete', 'move', 'create_process']
    assert reports['staged_loader'][-1][-1] == 0
    absent = reports['empty_application_tree']
    assert absent['normal'][-1] == absent['forced_without_media'][-1] == explorer
    assert absent['forced_with_media'][-1] == ['shell_execute', r'\Temp\AVNRecovery.exe']
    with PyFatFS(str(args.disk), offset=PARTITION_OFFSET, read_only=True) as fs:
        assert fs.exists(APP)
        forced_without_media = launch(image, fs, forced=True, removable=False)
        forced_with_media = launch(image, fs, forced=True, removable=True)
    assert forced_without_media[-1] == explorer
    assert forced_with_media[-1] == ['shell_execute', r'\Temp\AVNRecovery.exe']
    assert not any(row[0] == 'create_process' for row in forced_without_media + forced_with_media)
    reports['forced_before_existing_loader'] = {'without_media': forced_without_media,
                                                'with_media': forced_with_media}
    assert reports['before_install'][1:3] == [['protect_partition_double', 'Part00', 0x12, True],
                                              ['protect_partition_double', 'Part02', 0x12, True]]
    assert reports['writable_marker_present'] == reports['before_install'][3:]
    assert reports['protection_reapply_error'][1][-1] is False
    assert reports['protection_reapply_error'][-1] == reports['before_install'][-1]
    # The audited APP pair can populate a fresh host DiskA independently of
    # the faulted copies. No OEM rollback is performed by the host builder.
    with TemporaryDirectory(dir=ROOT / 'build') as work:
        restored = Path(work) / 'restored.img'
        assert build_image(args.restore_app, restored) == len(expected)
        with PyFatFS(str(restored), offset=PARTITION_OFFSET, read_only=True) as fs:
            assert inventory(fs) == expected
    recovery = {label: recovery_launcher(args.recovery, removable=removable, internal=internal)
                for label, removable, internal in (('removable', True, False), ('internal_fallback', False, True),
                                                   ('both_sources_missing', False, False))}
    recovery['both_copies_failed_temp_retained'] = recovery_launcher(args.recovery, retained_temp=True)
    emergency = ['shell_execute', r'\temp\install.exe', '/emergency']
    assert recovery['both_sources_missing'][-2] == emergency
    assert recovery['both_sources_missing'][-1][1].casefold().endswith('explorer.exe')
    assert recovery['both_copies_failed_temp_retained'][-1] == emergency
    result = {'scope': 'stock ARM launchers, storage/GUI API doubles, host FAT restore',
              'scenarios': reports, 'avn_recovery': recovery, 'fresh_host_restore_verified_files': len(expected)}
    if args.wince_media:
        result['wince_missing_loader'] = wince_missing_loader(args.disk, args.wince_media, args.rom)
        assert result['wince_missing_loader']['shell'] == {'path': r'\Windows\explorer.exe', 'return': 1}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
