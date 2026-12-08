"""Audit GD13MY APP allocation and measure committed FAT use in a RAM-only OEM run."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, unpack_from

from build_gd13my_app_archive import ARCHIVE_NAMES
from build_gd13my_diska import app_files

SECTOR = 512
FAT32_MASK = 0x0fffffff


def member_allocation(lengths, cluster):
    return sum((length + cluster - 1) // cluster * cluster for length in lengths)


def archive_stats(folder, cluster_sizes, include_members=False):
    files = [(folder / name).read_bytes() for name in ARCHIVE_NAMES]
    members = list(app_files(*files))
    lengths = [len(data) for _, data in members]
    report = {
        'members': len(members), 'logical_bytes': sum(lengths),
        'allocated_file_bytes': {cluster: member_allocation(lengths, cluster) for cluster in cluster_sizes},
        'largest_member_bytes': max(lengths),
        'archive_bytes': {name: len(data) for name, data in zip(ARCHIVE_NAMES, files)},
        'archive_sha256': {name: sha256(data).hexdigest() for name, data in zip(ARCHIVE_NAMES, files)},
    }
    if include_members:
        report['files'] = {
            path.casefold(): {'logical_bytes': len(data), 'allocated_at_512_bytes': member_allocation((len(data),), 512),
                              'allocated_at_16k_bytes': member_allocation((len(data),), 16384)}
            for path, data in members
        }
    return report


class FatUsage:
    """Count unavailable data clusters independently in each copy of the on-disk FAT."""

    def __init__(self, read, first, last):
        boot = read(first)
        sector, sectors_per_cluster, reserved, copies = unpack_from('<HBHB', boot, 11)
        total_sectors, fat_sectors = unpack_from('<II', boot, 32)
        self.clusters = (total_sectors - reserved - copies * fat_sectors) // max(sectors_per_cluster, 1)
        if (boot[510:] != b'\x55\xaa' or sector != SECTOR or not reserved or copies != 2
                or not sectors_per_cluster or sectors_per_cluster & (sectors_per_cluster - 1)
                or total_sectors > last - first + 1 or boot[17:19] != b'\0\0'
                or not 65525 <= self.clusters <= fat_sectors * 128 - 2):
            raise ValueError('Expected the measured two-copy 512-byte-sector FAT32 layout')
        self.start = first + reserved
        self.fat_sectors = fat_sectors
        self.cluster_bytes = sectors_per_cluster * SECTOR
        self.fat_sector_counts = {}
        self.used = [0] * copies
        self.max_used = self.used.copy()
        for lba in range(self.start, self.start + copies * fat_sectors):
            self.update(lba, read(lba))
        self.initial = self.used.copy()

    def update(self, lba, data):
        relative = lba - self.start
        if not 0 <= relative < len(self.used) * self.fat_sectors:
            return
        copy, offset = divmod(relative, self.fat_sectors)
        index = offset * 128
        used = sum(2 <= i < self.clusters + 2 and bool(value & FAT32_MASK)
                   for i, (value,) in enumerate(iter_unpack('<I', data), index))
        self.used[copy] += used - self.fat_sector_counts.get(lba, 0)
        self.fat_sector_counts[lba] = used
        self.max_used[copy] = max(self.max_used[copy], self.used[copy])

    def report(self):
        cluster = self.cluster_bytes
        return {'cluster_bytes': cluster, 'data_capacity_bytes': self.clusters * cluster,
                **{key: [count * cluster for count in values] for key, values in (
                    ('initial_used_bytes', self.initial), ('peak_used_bytes', self.max_used),
                    ('final_used_bytes', self.used))}}


def trace_oem(output, arguments):
    # This observation uses the existing WinCE test harness; all backing streams are read-only.
    import verify_gd13my_oem_media as bench

    class ObservedOverlay(dict):
        def __init__(self, card):
            self.card = card
            self.volumes = {}
            self.guest_written = {0: 0, 2: 0}

        def read(self, lba):
            data = self.card.initial_sectors.get(lba)
            if data is None:
                self.card.image.seek((lba - self.card.first_lba) * SECTOR)
                data = self.card.image.read(SECTOR)
            return data

        def initialize(self):
            parts = bench.disk_partition_ranges(self.read(self.card.first_lba))
            self.volumes = {p['index']: (p['lba'], FatUsage(self.read, *p['lba']))
                            for p in parts if p['index'] in (0, 2)}

        def __setitem__(self, key, value):
            if not self.volumes:
                self.initialize()
            for index, ((first, last), fat) in self.volumes.items():
                if first <= key <= last:
                    self.guest_written[index] += 1
                    fat.update(key, value)
            super().__setitem__(key, value)

    overlays = []

    class ObservedCard(bench.ReadOnlyHsMmc):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.overlay = ObservedOverlay(self)
            overlays.append(self.overlay)

    if '--volatile-writes' not in arguments or '--virtual-recovery-input' in arguments:
        raise ValueError('Use this observer with a normal RAM-only OEM update')
    bench.ReadOnlyHsMmc = ObservedCard
    import sys
    sys.argv[1:] = arguments
    result = bench.main()
    observer, = overlays
    if not observer.volumes:
        raise RuntimeError('No guest writes available to measure')
    with output.open('x', encoding='utf-8') as stream:
        json.dump({index: dict(fat.report(), observed_sector_writes=observer.guest_written[index])
                   for index, (_, fat) in observer.volumes.items()}, stream, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    archives = sub.add_parser('archives')
    archives.add_argument('stock', type=Path)
    archives.add_argument('candidate', type=Path)
    archives.add_argument('--members', action='store_true', help='Include a per-path allocation comparison')
    trace = sub.add_parser('trace-oem')
    trace.add_argument('output', type=Path)
    trace.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == 'trace-oem':
        return trace_oem(args.output, args.arguments)
    sizes = (512, 4096, 8192, 16384, 32768)
    report = {name: archive_stats(folder, sizes, args.members)
              for name, folder in (('stock', args.stock), ('candidate', args.candidate))}
    if args.members:
        old, new = (report[name].pop('files') for name in ('stock', 'candidate'))
        report['files'] = {
            path: {'stock': old.get(path), 'candidate': new.get(path),
                   'logical_delta': new.get(path, {}).get('logical_bytes', 0)
                   - old.get(path, {}).get('logical_bytes', 0)}
            for path in sorted(old.keys() | new.keys())
        }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
