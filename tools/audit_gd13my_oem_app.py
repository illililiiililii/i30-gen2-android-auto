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


def audit(media, disk, archive, journals, marker=False):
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

    sector_size, _, reserved, fat_count = unpack_from('<HBHB', volume, 11)
    fat_sectors, = unpack_from('<I', volume, 36)
    if (sector_size != 512 or fat_count != 2 or not reserved or not fat_sectors
            or (reserved + fat_count * fat_sectors) * sector_size >= len(volume)
            or volume[510:512] != b'\x55\xaa'):
        raise ValueError('Expected two FAT32 copies within the original DiskA')
    first, size = reserved * sector_size, fat_sectors * sector_size
    second = first + size
    mirror = volume[second:second + size]
    fats_equal = volume[first:second] == mirror
    for index in range(2):
        if index == 1 and not fats_equal:
            volume[first:second] = mirror
        with PyFatBytesIOFS(BytesIO(volume)) as fs:
            paths = list(fs.walk.files('/'))
            names = {path.casefold(): path for path in paths}
            install = names.pop('/install.a', None)
            if bool(install) != marker or (install and fs.getsize(install) != 1):
                raise ValueError('Unexpected OEM install marker')
            if len(names) + int(marker) != len(paths) or names.keys() != expected.keys():
                raise ValueError(f'Unexpected files on FAT {index + 1}')
            for key, path in names.items():
                if fs.readbytes(path) != expected[key]:
                    raise ValueError(f'FAT {index + 1} has a changed APP member: {path}')
        if fats_equal:
            break
    return {'app_members': len(expected), 'fat_views_verified': 2, 'fats_equal': fats_equal,
            'install_marker': marker, 'journal_count': len(journals)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media', type=Path)
    parser.add_argument('disk', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--journal', type=Path, action='append', default=[])
    parser.add_argument('--marker', action='store_true', help='Expect the one-byte prepared install marker')
    args = parser.parse_args()
    print(json.dumps(audit(args.media, args.disk, args.archive, args.journal, args.marker)))


if __name__ == '__main__':
    main()
