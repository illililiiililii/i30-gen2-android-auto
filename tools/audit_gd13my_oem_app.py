"""Audit both FAT32 views of a PC OEM APP update without materializing DiskA."""

import argparse
from io import BytesIO
import json
from pathlib import Path
from struct import unpack_from

from pyfatfs.PyFatFS import PyFatBytesIOFS

from build_gd13my_app_archive import ARCHIVE_NAMES
from build_gd13my_diska import app_files
from verify_gd13my_oem_media import (AppPartitionOverlay, DISK_START_LBA, disk_partition_ranges,
                                     read_update_journal)


def fat32_inventory(volume, partition_lba):
    """Describe the mirrored FAT32 bench layout before any directory traversal."""
    sector_size, cluster, reserved, copies = unpack_from('<HBHB', volume, 11)
    total, fat_sectors, flags, version, root = unpack_from('<IIHHI', volume, 32)
    if (sector_size != 512 or copies != 2 or not reserved or not fat_sectors
            or not cluster or cluster & (cluster - 1) or flags or version
            or total * sector_size != len(volume) or volume[17:21] != bytes(4)
            or volume[22:24] != bytes(2) or volume[510:512] != b'\x55\xaa'):
        raise ValueError('Expected the mirrored FAT32 DiskA bench profile')
    clusters = (total - reserved - copies * fat_sectors) // cluster
    if not 65525 <= clusters <= fat_sectors * 128 - 2 or not 2 <= root < clusters + 2:
        raise ValueError('Invalid DiskA FAT32 capacity or root cluster')
    fat = memoryview(volume)[reserved * 512:(reserved + copies * fat_sectors) * 512]
    size = fat_sectors * 512
    differences = []
    if fat[:size] != fat[size:]:
        for pos in range(0, size, 512):
            if fat[pos:pos + 512] != fat[size + pos:size + pos + 512]:
                differences.extend(pos // 4 + i for i, (a, b) in enumerate(zip(
                    unpack_from('<128I', fat, pos), unpack_from('<128I', fat, size + pos))) if a != b)
    first = partition_lba + reserved
    return {'data_clusters': clusters, 'fats_equal': not differences, 'fat_entries_different': len(differences),
            'fat_copy_lbas': [first, first + fat_sectors],
            'first_last_different_entries': [differences[0], differences[-1]] if differences else [],
            'first_copy_different_lbas': sorted({first + i // 128 for i in differences})}


def verify_allocation(fs, paths, data_clusters):
    """Check ownership even if a host-side marker operation made both tables identical."""
    owned = bytearray(data_clusters + 2)
    for path in ['/', *fs.walk.dirs('/'), *paths]:
        entry = fs.fs.root_dir if path == '/' else fs._get_dir_entry(path)
        first = entry.get_cluster()
        if not first and not entry.filesize and not entry.is_directory():
            continue
        for cluster in fs.fs.get_cluster_chain(first):
            if not 2 <= cluster < len(owned) or owned[cluster]:
                raise ValueError(f'Invalid, shared or cyclic DiskA cluster {cluster} at {path}')
            owned[cluster] = 1
    unowned = sum(1 for i in range(2, len(owned)) if not owned[i] and fs.fs.fat[i] & 0x0fffffff)
    if unowned:
        raise ValueError(f'DiskA has {unowned} unowned or unusable clusters')
    return sum(owned)


def audit(media, disk, archive, journals, marker=False, *, diagnose=False):
    members = dict(app_files(*((archive / name).read_bytes() for name in ARCHIVE_NAMES)))
    expected = {path.casefold(): data for path, data in members.items()}
    if len(members) != len(expected):
        raise ValueError('APP archive contains conflicting path case')
    with media.open('rb') as full, disk.open('rb') as app:
        parts = disk_partition_ranges(full.read(512))
        start, end = next(part['lba'] for part in parts if part['index'] == 0)
        backing = AppPartitionOverlay(full, app)
        offset = (start - DISK_START_LBA) * 512
        backing.seek(offset)
        volume = bytearray(backing.read((end - start + 1) * 512))
    for path in journals:
        for lba, data in read_update_journal(path, parts).items():
            if start <= lba <= end:
                index = (lba - start) * 512
                volume[index:index + 512] = data

    inventory = fat32_inventory(volume, start - DISK_START_LBA)
    if not inventory['fats_equal']:
        if diagnose:
            return {**inventory, 'app_members': None, 'fat_views_verified': 0, 'journal_count': len(journals)}
        raise ValueError(f'DiskA FAT32 mirrors disagree: {inventory}')
    # Both tables are byte-identical. Read one view without changing either copy.
    with PyFatBytesIOFS(BytesIO(volume)) as fs:
        paths = list(fs.walk.files('/'))
        inventory['owned_clusters'] = verify_allocation(fs, paths, inventory['data_clusters'])
        names = {path.casefold(): path for path in paths}
        install = names.pop('/install.a', None)
        if bool(install) != marker or (install and fs.getsize(install) != 1):
            raise ValueError('Unexpected OEM install marker')
        if len(names) + int(marker) != len(paths) or names.keys() != expected.keys():
            raise ValueError('Unexpected files on DiskA')
        for key, path in names.items():
            if fs.readbytes(path) != expected[key]:
                raise ValueError(f'DiskA has a changed APP member: {path}')
    return {**inventory, 'app_members': len(expected), 'fat_views_verified': 2,
            'install_marker': marker, 'journal_count': len(journals)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media', type=Path)
    parser.add_argument('disk', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--journal', type=Path, action='append', default=[])
    parser.add_argument('--marker', action='store_true', help='Expect the one-byte prepared install marker')
    parser.add_argument('--diagnose', action='store_true',
                        help='On a mismatch print FAT diagnostics, skip traversal and still exit nonzero')
    args = parser.parse_args()
    report = audit(args.media, args.disk, args.archive, args.journal, args.marker, diagnose=args.diagnose)
    print(json.dumps(report))
    if not report['fats_equal']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
