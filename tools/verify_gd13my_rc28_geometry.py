"""Read-only evidence check for the held RC no-format control, not a deployment gate."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from struct import pack, unpack_from

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_SP)
from inspect_firmware import pe
from probe_gd13my_geometry import ROM_SHA
from verify_gd13my_oem_media import DISK_START_LBA, disk_partition_ranges, installer_stage_passed

CONTROL = 'a975ae598b23b0d9071b303fe5c323e4fc13816d4a08597c63badb1cfc1aa197'
INSTALLER = 'cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a'
EVIDENCE = '25f6b310ecc964d149d294da89a75534e2e45cdea786875f94143ad631d1bbdb'
GUARDS = ((4098, 4113), (528386, 528401), (839682, 839745))
STAGES = ('fresh-prepare', 'apply', 'cold-candidate', 'rollback-prepare', 'rollback-apply', 'cold-rollback')


def format_decision(data, forced, ini_result, preliminary):
    """Run the OEM decision only. Do not execute a partition or file operation."""
    if sha256(data).hexdigest() != INSTALLER:
        raise ValueError('Unexpected OEM installer')
    image = pe(data)
    base = int(image['image_base'], 16)
    if base != 0x10000:
        raise ValueError('Unexpected installer base')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x60000)
    for section in image['sections']:
        offset = section['raw_pointer']
        if section['raw_size']:
            cpu.mem_write(base + section['rva'], data[offset:offset + section['raw_size']])
    scratch = 0x20000000
    cpu.mem_map(scratch, 0x2000)
    cpu.reg_write(UC_ARM_REG_SP, scratch + 0x1f00)
    cpu.mem_write(0x59cfc, pack('<I', forced))
    keys = []
    stops = {0x143e8: 'emergency_format_call', 0x144ac: 'normal_backup_format_path',
             0x14404: 'no_format_success', 0x147f4: 'failure'}

    def helper(uc, pc, _size, _data):
        if pc in stops:
            uc.emu_stop()
            return
        ret = 1
        if pc == 0x13ff4:
            ret = preliminary
        elif pc == 0x12b18:
            src = uc.reg_read(UC_ARM_REG_R1)
            keys.append(bytes(uc.mem_read(src, 32)).decode('utf-16le').split(chr(0))[0])
            uc.mem_write(uc.reg_read(UC_ARM_REG_R0), pack('<I', scratch + 0x100 * len(keys)))
        elif pc == 0x13270:
            if keys != ['format', 'app']:
                raise ValueError(f'Unexpected INI arguments {keys}')
            ret = ini_result
        # 0x38514 decrements the temporary string's reference count.
        uc.reg_write(UC_ARM_REG_R0, ret)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    for addr in (*stops, 0x13ff4, 0x12b18, 0x13270, 0x38514):
        cpu.hook_add(UC_HOOK_CODE, helper, begin=addr, end=addr)
    cpu.emu_start(0x143b0, 0x14800, count=180)
    return stops[cpu.reg_read(UC_ARM_REG_PC)]


def decision_matrix(data):
    rows = []
    for forced in (0, 1):
        for setting in (0, 1):
            for preliminary in (0, 1):
                result = format_decision(data, forced, setting, preliminary)
                expected = ('emergency_format_call' if forced else 'failure' if not preliminary
                            else 'normal_backup_format_path' if setting else 'no_format_success')
                if result != expected:
                    raise ValueError(f'Unexpected decision {result}')
                rows.append(dict(forced=forced, format=setting, preliminary=preliminary, outcome=result))
    return rows


def compare_layouts(kernel):
    """Test a layout hypothesis. These values are not a partition table for a vehicle."""
    from inspect_ce import inspect_rom
    from probe_gd13my_geometry import extract, place
    from probe_gd13my_tfat_guard import rom_file
    from probe_gd13my_tfat_layout import formatter_text, run_formatter

    code, _ = extract(kernel)
    index, read = inspect_rom(kernel, include_reader=True)
    hive = rom_file(index, read, 'default.hv')
    for offset, name, folder in ((0x232f0, 'Part00', 'DiskA'), (0x23294, 'Part01', 'DiskA3'),
                                  (0x23238, 'Part02', 'DiskA2')):
        if (hive[offset:offset + 12] != name.encode('utf-16le')
                or not hive[offset + 34:].startswith(('Folder' + folder + chr(0)).encode('utf-16le'))):
            raise ValueError('Unexpected storage profile records')
    fmt = formatter_text(index, read)
    guesses = []
    for (low, high), length in zip(GUARDS, (524288, 311296, 7168000), strict=True):
        cluster = high - low + 1
        result = run_formatter(*fmt, length, 512, cluster, 32, 2)
        first = low - result['metadata_sectors']
        guesses.append({'assumed_length': length, 'assumed_cluster_sectors': cluster,
                        'formatter_metadata': result['metadata_sectors'], 'inferred_start': first})
    if [g['inferred_start'] for g in guesses] != [2, 524290, 835586]:
        raise ValueError('Formatter hypothesis changed')
    trials = []
    for adjacent in (524290, 526336):
        for flags in (1, 5):
            row = place(code, 524288, adjacent=adjacent, flags=flags)
            if (row['ok'], row['start'], row['size']) != (1, 1, 524287):
                raise ValueError('Unexpected placement under the PC primary-partition model')
            trials.append(dict(adjacent=adjacent, flags=flags, **row))
    return {'unverified_layout_hypothesis': guesses, 'pc_placement_control': trials}


def check_ranges(ranges, partitions, phase):
    counts = [0, 0, 0]
    previous = DISK_START_LBA
    for low, high in ranges:
        if low <= previous or low > high:
            raise ValueError('Overlapping or reversed write ranges')
        previous = high
        first, last = low - DISK_START_LBA, high - DISK_START_LBA
        if any(first <= end and last >= start for start, end in GUARDS):
            raise ValueError(f'{phase} intersects a moviDisk guarded span')
        if 5120 <= first <= last <= 526335 and not phase.startswith('cold-'):
            counts[0] += high - low + 1
        elif partitions[2]['lba'][0] <= low <= high <= partitions[2]['lba'][1] and not phase.endswith('apply'):
            counts[2] += high - low + 1
        else:
            raise ValueError(f'{phase} unexpected write at {first}..{last}')
    return counts


def replay(folder, ranges, metadata):
    """Consume every journal record but retain only FAT and the first root block."""
    digest = sha256()
    with (folder / 'writes.bin').open('rb') as stream:
        for low, high in ranges:
            for sector in range(low, high + 1):
                record = stream.read(516)
                if len(record) != 516 or unpack_from('<I', record)[0] != sector:
                    raise ValueError(f'Journal and report diverge at {sector}')
                digest.update(record)
                pos = (sector - DISK_START_LBA - 5120) * 512
                if 0 <= pos < len(metadata):
                    metadata[pos:pos + 512] = record[4:]
        if stream.read(1):
            raise ValueError('Journal has trailing bytes')
    return digest.hexdigest()


def layout(metadata):
    size = 4608 * 512
    fat = memoryview(metadata)[:size]
    if fat != memoryview(metadata)[size:2 * size]:
        raise ValueError('FAT mirrors differ')
    root = memoryview(metadata)[2 * size:]
    app, = (i for i in range(0, 512, 32) if root[i:i + 12] == b'APPLICAT   \x10')
    cluster = unpack_from('<H', root, app + 20)[0] << 16 | unpack_from('<H', root, app + 26)[0]
    chain = []
    while cluster < 0xffffff8:
        if not 2 <= cluster < 512002 or cluster in chain or len(chain) >= 512:
            raise ValueError('Invalid Application directory chain')
        chain.append(cluster)
        cluster = unpack_from('<I', fat, cluster * 4)[0] & 0xfffffff
    return {'fat_sha256': sha256(fat).hexdigest(), 'application_directory_clusters': chain}


def verify(control, run):
    with control.open('rb') as src:
        if file_digest(src, 'sha256').hexdigest() != CONTROL:
            raise ValueError('Expected the immutable PC control image')
        src.seek(0)
        parts = disk_partition_ranges(src.read(512))
        src.seek(5120 * 512)
        metadata = bytearray(src.read((4608 * 2 + 1) * 512))
    results = {'initial': layout(metadata)}
    evidence = sha256()
    seeds = 0
    for stage in STAGES:
        folder = run / stage
        data = (folder / 'report.json').read_bytes()
        evidence.update(sha256(data).digest())
        report = json.loads(data)
        ranges = report['overlay_lba_ranges']
        counts = check_ranges(ranges, parts, stage)
        measured = [dict(p, overlay_sectors=counts[p['index']]) for p in parts]
        writes = report['media']['write_outcomes']
        if (measured != report['internal_partitions'] or report['rom_sha256'] != ROM_SHA
                or report['stop'] != 'guest_stopped' or report['update_seed_sectors'] != seeds
                or report['disk_write_errors'] or not writes.get('completed')
                or writes != {'started': writes['completed'], 'completed': writes['completed']}):
            raise ValueError(f'Unexpected ROM, writes or predecessor counts for {stage}')
        serial = (folder / 'oem.serial.log').read_bytes()
        evidence.update(sha256(serial).digest())
        row = {'partition_sectors_written': counts,
               'open_partition_failures': serial.count(b'OpenPartition fail!!! (err:2)'),
               'serial_bytes_truncated': report['serial_capture']['truncated_bytes']}
        if stage.startswith('cold-'):
            if report['usb_storage'] is not None or 'menu_rendered' not in report['stock_menu']:
                raise ValueError(f'Incomplete USB-less boot for {stage}')
            row['scope'] = 'Reported ranges only. Cold settings writes not carried forward.'
        else:
            apply = stage.endswith('apply')
            if not installer_stage_passed('applied' if apply else 'prepared', report):
                raise ValueError(f'Incomplete stage {stage}')
            trace = report['native_installer']
            if apply:
                if ('app_normal_format_test' not in trace or
                        {'app_force_format_call', 'app_normal_format_enabled', 'app_format_helper'} & trace.keys()):
                    raise ValueError('Unexpected partition/format branch')
            elif 'files_verified' not in trace or not report['ui_commands']:
                raise ValueError('Missing OEM preparation evidence')
            row['journal_sha256'] = replay(folder, ranges, metadata)
            evidence.update(bytes.fromhex(row['journal_sha256']))
            row.update(layout(metadata))
            seeds += sum(counts)
        results[stage] = row
    packages = {EVIDENCE: 'RC1',
                'fe54eb22f6ec39dbb5753e38272160953abfd1d29e0df4ca786f2eee1e7c8e22': 'RC2'}
    if evidence.hexdigest() not in packages:
        raise ValueError('Held reports, serial logs or raw sector journals changed')
    results['candidate'] = packages[evidence.hexdigest()]
    return results


def verify_retries(control, run, media, stock):
    """Check the two distinct restart histories against the canonical APP bytes."""
    from audit_gd13my_oem_app import audit
    from build_gd13my_app_archive import ARCHIVE_NAMES, stock_members
    stock_members(*[(stock / name).read_bytes() for name in ARCHIVE_NAMES])
    with control.open('rb') as src:
        if file_digest(src, 'sha256').hexdigest() != CONTROL:
            raise ValueError('Wrong PC control')
        src.seek(0)
        parts = disk_partition_ranges(src.read(512))
    results = {}
    for retry, cold, intermediate in (
            ('retry-original', 'cold-retry', ()),
            ('retry-after-cut', 'cold-retry2', ('fault-boot', 'cut-restore'))):
        seeds, journals = 0, []
        for stage in ('fresh-prepare', 'late-read', *intermediate, retry, cold):
            folder = run / stage
            report = json.loads((folder / 'report.json').read_bytes())
            counts = check_ranges(report['overlay_lba_ranges'], parts, stage)
            measured = [dict(p, overlay_sectors=counts[p['index']]) for p in parts]
            writes = report['media']['write_outcomes']
            trace = report.get('native_installer') or {}
            if (report['rom_sha256'] != ROM_SHA or report['update_seed_sectors'] != seeds or
                    report['disk_write_errors'] or measured != report['internal_partitions'] or
                    not writes.get('completed') or writes != dict.fromkeys(('started', 'completed'), writes['completed'])):
                raise ValueError(f'Unexpected state or write scope at {stage}')
            if stage == cold:
                if (report['stop'] != 'guest_stopped' or report['usb_storage'] is not None or
                        not report['stock_menu'].get('menu_rendered')):
                    raise ValueError(f'No verified USB-less boot at {stage}')
                break
            if stage == 'fresh-prepare':
                if not installer_stage_passed('prepared', report):
                    raise ValueError('Missing preparation')
            elif stage == 'fault-boot':
                if (report['usb_storage'] is not None or report['stock_menu'].get('menu_rendered') or
                        b'CStateSystemFault::onTimer' not in (folder / 'oem.serial.log').read_bytes()):
                    raise ValueError('Missing failed intermediate boot')
            elif stage == 'late-read':
                serial = (folder / 'oem.serial.log').read_bytes()
                if (b'ScsiReadWrite ERROR:1785' not in serial or b'APP.spd.000(read:' not in serial or
                        'app_member_dispatch' not in trace or 'apply_completion_status' in trace):
                    raise ValueError('Late read failure not established')
            else:
                checkpoint = 'applied' if stage == retry else 'app-started'
                if (not installer_stage_passed(checkpoint, report) or counts[2] or
                        'app_normal_format_test' not in trace or
                        {'app_force_format_call', 'app_normal_format_enabled', 'app_format_helper'} & trace.keys()):
                    raise ValueError(f'Unexpected format or installer stage at {stage}')
            seeds += sum(counts)
            journals.append(folder / 'writes.bin')
        summary = audit(media, control, stock, journals)
        if summary['app_members'] != 119 or summary['fat_views_verified'] != 2 or not summary['fats_equal']:
            raise ValueError('Incomplete stock APP')
        results[retry] = summary
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    parser.add_argument('installer', type=Path)
    parser.add_argument('control', type=Path)
    parser.add_argument('run', type=Path)
    parser.add_argument('--retries', type=Path, nargs=2, metavar=('MEDIA', 'STOCK_APP'))
    args = parser.parse_args()
    print(json.dumps({'storage_geometry': compare_layouts(args.kernel.read_bytes()),
                      'arm_format_matrix': decision_matrix(args.installer.read_bytes()),
                      'pc_control': verify(args.control, args.run),
                      'retry_checks': verify_retries(args.control, args.run, *args.retries) if args.retries else None,
                      'hardware': 'unverified'}, indent=2))
