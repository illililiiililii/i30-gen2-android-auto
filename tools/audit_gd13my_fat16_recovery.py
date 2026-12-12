"""Verify both FAT views of stock APP restored by a PC TFAT16 recovery run."""

import argparse
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
from struct import unpack_from

from pyfatfs.PyFatFS import PyFatBytesIOFS

from build_gd13my_app_archive import ARCHIVE_NAMES, stock_members
from verify_gd13my_oem_media import (AppPartitionOverlay, DISK_START_LBA, disk_partition_ranges, installer_stage_passed,
                                     iter_recovery_journal, read_recovery_series, read_update_journal)


def audit_allocation(volume, data_offset, cluster_bytes, fat_offset, fat_bytes, partition_start):
    """Walk raw short entries before following long names through PyFatFS."""
    clusters = (len(volume) - data_offset) // cluster_bytes
    if not (4085 <= clusters < 65525 and (clusters + 2) * 2 <= fat_bytes):
        raise ValueError('Inconsistent FAT16 data capacity')
    fat = unpack_from(f'<{clusters + 2}H', volume, fat_offset)
    if fat[0] != (0xff00 | volume[21]) or fat[1] < 0xfff8:
        raise ValueError('Unexpected reserved FAT16 entries')
    owners = set()
    guarded = []
    root = data_offset - 512 * 32  # Fixed GD13MY root with 512 entries.
    pending = [('', [root])]
    while pending:
        parent, offsets = pending.pop()
        for offset in offsets:
            length = cluster_bytes if parent else 512 * 32
            for pos in range(offset, offset + length, 32):
                if volume[pos] == 0:
                    break
                attributes = volume[pos + 11]
                if volume[pos] == 0xe5 or attributes & 8:  # Deleted, volume label or LFN.
                    continue
                name = bytes(volume[pos:pos + 11])
                if name in (b'.          ', b'..         '):
                    continue
                path = parent + '/' + name.decode('ascii', errors='replace').rstrip()
                first, size = unpack_from('<HI', volume, pos + 26)
                directory = bool(attributes & 16)
                if not first and not directory and not size:
                    continue
                chain = []
                current = first
                while True:
                    if not 2 <= current < len(fat) or current in owners:
                        raise ValueError(f'Invalid, cyclic or shared FAT16 cluster {current} at {path}')
                    owners.add(current)
                    address = data_offset + (current - 2) * cluster_bytes
                    chain.append(address)
                    start = partition_start + address // 512
                    end = start + cluster_bytes // 512 - 1
                    if start <= 4113 and end >= 4098:
                        guarded.append({'short_path': path, 'cluster': current,
                                        'overlap_lbas': [max(4098, start), min(4113, end)]})
                    current = fat[current]
                    if current >= 0xfff8:
                        break
                if directory:
                    pending.append((path, chain))
                elif len(chain) != (size + cluster_bytes - 1) // cluster_bytes:
                    raise ValueError(f'Unexpected FAT16 file allocation at {path}')
            else:
                continue
            break  # End of directory, including any remaining clusters.
    orphan = next((i for i in range(2, len(fat)) if fat[i] and i not in owners), None)
    if orphan is not None:
        raise ValueError(f'Unowned or unusable FAT16 cluster {orphan}')
    return {'owned_clusters': len(owners), 'guard_intersections': guarded}


def audit_geometry(source, journals):
    """Measure successive DiskA layouts using only sectors recorded by the bench."""
    media_sectors = source.stat().st_size // 512
    with source.open('rb') as stream:
        mbr = stream.read(512)
    stages = []
    for path in journals:
        records = iter_recovery_journal(path, mbr, media_sectors)
        _, recovered = next(records)
        old_start, old_count = unpack_from('<II', mbr, 454)
        mbr = recovered
        start, count = unpack_from('<II', mbr, 454)
        boot = None
        sectors = 1
        for lba, data in records:
            if lba == DISK_START_LBA + start:
                boot = data
            sectors += 1
        if boot is None or boot[510:] != b'\x55\xaa' or unpack_from('<H', boot, 11)[0] != 512:
            raise ValueError('The journal does not include a valid DiskA boot sector')
        total = unpack_from('<H', boot, 19)[0] or unpack_from('<I', boot, 32)[0]
        if total != count:
            raise ValueError('The journal MBR and DiskA boot sector disagree')
        cluster, reserved, fats, root_entries = unpack_from('<BHBH', boot, 13)
        fat16_sectors, = unpack_from('<H', boot, 22)
        fat_sectors = fat16_sectors or unpack_from('<I', boot, 36)[0]
        root_sectors = (root_entries * 32 + 511) // 512
        overhead = reserved + fats * fat_sectors + root_sectors
        if (not cluster or cluster & (cluster - 1) or not (reserved and fats and fat_sectors)
                or overhead >= count):
            raise ValueError('The journal has invalid DiskA allocation geometry')
        clusters, tail = divmod(count - overhead, cluster)
        label_offset = 54 if fat16_sectors else 82
        label = boot[label_offset:label_offset + 8].decode('ascii').strip()
        stages.append({'journal': path.name, 'old_start': old_start, 'start': start,
                       'old_sectors': old_count, 'sectors': count, 'bpb_sectors': total,
                       'partition_bytes_lost': (old_count - count) * 512, 'journal_sectors': sectors,
                       'last_lba': start + count - 1, 'first_data_lba': start + overhead,
                       'sectors_per_cluster': cluster, 'fat_copies': fats,
                       'data_clusters': clusters, 'data_capacity_bytes': clusters * cluster * 512,
                       'unclustered_tail_sectors': tail,
                       'bpb_label': label})
        if label == 'TFAT16' and start == old_start and count == old_count - 1:
            stages[-1]['recoveries_to_first_cluster_loss_if_geometry_unchanged'] = tail + 1
    return {'audit_scope': 'partition geometry', 'stages': stages,
            'total_partition_bytes_lost': sum(item['partition_bytes_lost'] for item in stages)}


def audit(source, journal_path, stock, updates=(), disk=None, *, prior_recoveries=()):
    expected = {key.casefold(): value for key, value in stock_members(*(
        (stock / name).read_bytes() for name in ARCHIVE_NAMES)).items()}
    app_source = disk.open('rb') if disk else nullcontext()
    with source.open('rb') as stream, app_source as app:
        source_mbr = stream.read(512)
        records, recovered = read_recovery_series((*prior_recoveries, journal_path), source_mbr,
                                                  source.stat().st_size // 512)
        del records[DISK_START_LBA]
        partitions = disk_partition_ranges(recovered)
        for update in updates:
            records.update(read_update_journal(update, partitions))
        start, count = unpack_from('<II', recovered, 454)
        backing = AppPartitionOverlay(stream, app) if app is not None else stream
        backing.seek(start * 512)
        volume = bytearray(backing.read(count * 512))
    for lba, data in records.items():
        offset = (lba - DISK_START_LBA - start) * 512
        if 0 <= offset < len(volume):
            volume[offset:offset + 512] = data

    bytes_per_sector, cluster, reserved, fat_count, entries = unpack_from('<HBHBH', volume, 11)
    sectors_per_fat, = unpack_from('<H', volume, 22)
    total = unpack_from('<H', volume, 19)[0] or unpack_from('<I', volume, 32)[0]
    first_root = start + reserved + fat_count * sectors_per_fat
    root_sectors = (entries * 32 + 511) // 512
    if (len(volume) != count * 512 or recovered[450] != 6 or volume[54:62] != b'TFAT16  ' or volume[510:512] != b'\x55\xaa'
            or (bytes_per_sector, cluster, fat_count, entries) != (512, 16, 2, 512)
            or total != count or not reserved or not sectors_per_fat or first_root + root_sectors > 4098):
        raise ValueError('Expected a stock TFAT16 boot record and fixed root before the protected sectors')

    def check_files():
        with PyFatBytesIOFS(BytesIO(volume)) as fs:
            paths = list(fs.walk.files('/'))
            observed = {path.casefold(): path for path in paths}
            if (len(paths) != len(observed) or observed.keys() != expected.keys()
                    or not fs.isdir('/Application') or '/application/ucomh_new.exe' not in observed):
                raise ValueError('Recovered DiskA does not expose the expected stock APP tree and loader')
            for key, path in observed.items():
                if fs.readbytes(path) != expected[key]:
                    raise ValueError(f'Recovered APP file differs from stock: {path}')

    first_fat = reserved * 512
    fat_bytes = sectors_per_fat * 512
    next_fat = first_fat + fat_bytes
    mirror = volume[next_fat:next_fat + fat_bytes]
    equal = volume[first_fat:next_fat] == mirror
    data_offset = (first_root + root_sectors - start) * 512
    allocation = audit_allocation(volume, data_offset, cluster * 512, first_fat, fat_bytes, start)
    check_files()
    if not equal:
        audit_allocation(volume, data_offset, cluster * 512, next_fat, fat_bytes, start)
        # Let PyFatFS use the second on-disk FAT as its primary on an in-memory copy.
        volume[first_fat:next_fat] = mirror
        check_files()
        raise ValueError('Recovered FAT16 mirrors disagree despite readable APP files')
    return {**allocation, 'partition_start': start, 'partition_sectors': count, 'bpb': 'TFAT16',
            'cluster_sectors': cluster, 'fixed_root_lbas': [first_root, first_root + root_sectors - 1],
            'fat_mirrors_equal': equal, 'fat_views_verified': 2, 'stock_members': len(expected),
            'loader_reachable': True, 'install_marker_absent': True, 'journal_sectors': len(records) + 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media', type=Path)
    parser.add_argument('journal', type=Path)
    parser.add_argument('report', type=Path, nargs='?', help='OEM bench JSON from the same recovery run')
    parser.add_argument('--stock', type=Path, help='Official GD13MY APP directory')
    parser.add_argument('--disk', type=Path, help='Same compact DiskA overlay used in the recovery run')
    parser.add_argument('--geometry-only', action='store_true', help='Audit MBR and BPB without reading APP contents')
    parser.add_argument('--next-recovery', type=Path, action='append', default=[],
                        help='Additional emergency journals in the order they were applied')
    parser.add_argument('--update-journal', type=Path, action='append', default=[],
                        help='Replay later normal-update journals in order and give the final apply report')
    args = parser.parse_args()
    if args.geometry_only:
        if args.report or args.stock or args.update_journal or args.disk:
            parser.error('--geometry-only accepts recovery journals only')
        print(json.dumps(audit_geometry(args.media, (args.journal, *args.next_recovery)), indent=2))
        return
    if args.report is None or args.stock is None or args.next_recovery:
        parser.error('APP audit requires an OEM report and --stock')
    report = json.loads(args.report.read_bytes())
    if not report.get('usb_storage') or not installer_stage_passed('applied', report):
        raise ValueError('Expected the matching OEM apply report with successful installer completion')
    if args.update_journal:
        if 'app_format_helper' in report['native_installer']:
            raise ValueError('A normal follow-up apply must preserve the recovery volume')
        expected_sectors = sum(p['overlay_sectors'] for p in report['internal_partitions'])
        if args.update_journal[-1].stat().st_size != expected_sectors * 516:
            raise ValueError('Final normal update journal and report disagree')
    elif 'app_force_format_call' not in report['native_installer']:
        raise ValueError('Expected the stock emergency APP format path')
    for partition in report['internal_partitions']:
        if partition['index'] != 0 and partition['overlay_sectors']:
            raise ValueError('The recovery journal changed a non-APP partition')
    if 'compact_diska' in report and report['compact_diska'] != bool(args.disk):
        raise ValueError('Supply the original compact DiskA precisely when the recovery report used one')
    result = audit(args.media, args.journal, args.stock, args.update_journal, args.disk)
    if not args.update_journal:
        with args.media.open('rb') as stream:
            source_mbr = stream.read(512)
        original = next(item for item in disk_partition_ranges(source_mbr) if item['index'] == 0)
        reported = next(item for item in report['internal_partitions'] if item['index'] == 0)
        first, last = original['lba']
        # The report counts writes within the original partitions. A validated
        # relocation also puts some new DiskA sectors in the old leading gap.
        records = iter_recovery_journal(args.journal, source_mbr, args.media.stat().st_size // 512)
        recorded_in_original = sum(first <= lba <= last for lba, _ in records)
        if reported['lba'] != original['lba'] or reported['overlay_sectors'] != recorded_in_original:
            raise ValueError('Recovery journal and original DiskA write count disagree')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
