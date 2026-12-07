"""Materialize a completed OEM bench RAM journal into new image copies for a subsequent boot."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import shutil
from struct import unpack_from
from tempfile import TemporaryDirectory

from build_gd13my_app_archive import validate_output_scope
from view_gd13my import AppPartitionOverlay, DISK_START_LBA


def replay(disk, media, journal, report, output, *, app_only=False, settings_overlay=False):
    if app_only and settings_overlay:
        raise ValueError('Choose either APP-only or APP and settings-journal replay')
    output = validate_output_scope(output)
    partitions = report['internal_partitions']
    expected = {p['index']: p['overlay_sectors'] for p in partitions}
    seen = dict.fromkeys(expected, 0)
    size = media.stat().st_size
    if report['media']['disk_start_lba'] != DISK_START_LBA:
        raise ValueError('Journal and media have different base LBAs')
    with media.open('rb') as full, disk.open('rb') as app:
        overlay = AppPartitionOverlay(full, app)
        full.seek(0)
        mbr = full.read(512)
    layout = {}
    for index in range(4):
        start, count = unpack_from('<II', mbr, 454 + 16 * index)
        if count:
            layout[index] = [DISK_START_LBA + start, DISK_START_LBA + start + count - 1]
    if layout != {p['index']: p['lba'] for p in partitions}:
        raise ValueError('Journal partition layout differs from source images')
    ranges = report['overlay_lba_ranges']
    if (any(low > high for low, high in ranges)
            or any(end >= start for (_, end), (start, _) in zip(ranges, ranges[1:]))):
        raise ValueError('Journal ranges must be ordered and nonoverlapping')
    if journal.stat().st_size != 516 * sum(b - a + 1 for a, b in ranges):
        raise ValueError('Incomplete journal or sector count mismatch')
    if app_only:
        first = DISK_START_LBA + overlay.start // 512
        end = DISK_START_LBA + overlay.end // 512
        if any(not first <= low <= high < end for low, high in ranges):
            raise ValueError('APP-only replay requires every journal sector to lie inside DiskA')
    if settings_overlay:
        if 2 not in layout:
            raise ValueError('Settings replay requires an existing DiskA3 partition')
        allowed = (layout[0], layout[2])
        for low, high in ranges:
            covered = sum(max(0, min(high, last) - max(low, first) + 1) for first, last in allowed)
            if covered != high - low + 1:
                raise ValueError('Settings replay requires every sector to lie inside DiskA or DiskA3')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / 'images'
        staging.mkdir()
        shutil.copyfile(disk, staging / 'app.img')
        if not (app_only or settings_overlay):
            shutil.copyfile(media, staging / 'internal.img')
        full_image = ((staging / 'internal.img').open('r+b')
                      if not (app_only or settings_overlay) else nullcontext())
        settings_journal = ((staging / 'settings.bin').open('xb') if settings_overlay else nullcontext())
        with (full_image as full, settings_journal as settings, journal.open('rb') as records,
              (staging / 'app.img').open('r+b') as app):
            for low, high in ranges:
                for lba in range(low, high + 1):
                    record = records.read(516)
                    offset = (lba - DISK_START_LBA) * 512
                    if (len(record) != 516 or unpack_from('<I', record)[0] != lba or
                            not 0 <= offset <= size - 512):
                        raise ValueError(f'Invalid or unbacked sector at LBA {lba}')
                    if settings is not None and not overlay.start <= offset < overlay.end:
                        settings.write(record)
                    else:
                        dest = app if overlay.start <= offset < overlay.end else full
                        dest.seek(offset)
                        dest.write(record[4:])
                    for index, (first, last) in layout.items():
                        if first <= lba <= last:
                            seen[index] += 1
                            break
        if seen != expected:
            raise ValueError('RAM sector counts differ from the boot report')
        staging.rename(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('disk', 'media', 'journal', 'report', 'output'):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--app-only', action='store_true', help='Reuse the full image and write only a new compact DiskA')
    mode.add_argument('--settings-overlay', action='store_true',
                      help='Write compact DiskA and a DiskA3 journal for --settings-journal')
    args = parser.parse_args()
    replay(args.disk, args.media, args.journal, json.loads(args.report.read_bytes()), args.output,
           app_only=args.app_only, settings_overlay=args.settings_overlay)
