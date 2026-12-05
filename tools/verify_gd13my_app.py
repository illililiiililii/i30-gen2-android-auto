"""Read-only checksum and full member comparison for a GD13MY .061 APP archive."""

import argparse
from hashlib import md5, sha256
import json
from pathlib import Path
from struct import unpack_from
from zlib import crc32, error as ZlibError

from build_gd13my_app_archive import ARCHIVE_HASHES, ARCHIVE_NAMES, assemble, stock_members
from build_gd13my_diska import SOURCE, app_files


def read_archive(directory):
    if not directory.is_dir():
        raise ValueError(f'APP archive directory is missing: {directory}')
    header, payload = ((directory / name).read_bytes() for name in ARCHIVE_NAMES)
    files = {
        path: {'bytes': len(data), 'sha256': sha256(data).hexdigest()}
        for path, data in app_files(header, payload)
    }
    if (unpack_from('<I', header, 0x104)[0] != len(files) or
            unpack_from('<I', header, 0x110)[0] != sum(row['bytes'] for row in files.values()) or
            unpack_from('<I', header, 0x118)[0] != len(payload)):
        raise ValueError('APP header aggregate member count or size mismatch')
    checksums = {
        name: {'bytes': len(data), 'crc32': f'{crc32(data):08x}', 'md5': md5(data).hexdigest(),
               'sha256': sha256(data).hexdigest()}
        for name, data in zip(ARCHIVE_NAMES, (header, payload), strict=True)
    }
    return checksums, files


def verify(directory, *, expected=None, allow_changes=(), stock=SOURCE):
    reference, original = read_archive(stock)
    if tuple(reference[name]['sha256'] for name in ARCHIVE_NAMES) != ARCHIVE_HASHES:
        raise ValueError('Stock GD13MY .061 APP reference hash mismatch')
    checksums, files = ((reference, original) if directory.resolve() == stock.resolve()
                        else read_archive(directory))
    if expected is not None and checksums != expected['archive']:
        raise ValueError('APP CRC32, MD5, SHA-256 or file size differs from the supplied manifest')
    changed = sorted(path for path in original.keys() | files.keys()
                     if original.get(path) != files.get(path))
    if set(changed) != set(allow_changes):
        raise ValueError(f'APP member change set differs from the expected selection: {changed!r}')
    return {'archive': checksums, 'members': len(files), 'changed_members': changed,
            'members_sha256': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--expected', type=Path, help='Previous trusted JSON output to verify')
    parser.add_argument('--allow-change', action='append', default=[], metavar='/Application/PATH')
    parser.add_argument('--stock', type=Path, default=SOURCE, help='Directory holding the audited .061 APP pair')
    parser.add_argument('--check-stock-rebuild', action='store_true',
                        help='Also reconstruct the stock archive in memory and compare its bytes')
    args = parser.parse_args()
    try:
        expected = json.loads(args.expected.read_text(encoding='utf-8')) if args.expected else None
        report = verify(args.archive, expected=expected, allow_changes=args.allow_change, stock=args.stock)
        if args.check_stock_rebuild:
            header, payload = original = tuple((args.stock / name).read_bytes() for name in ARCHIVE_NAMES)
            rebuilt = assemble(header, payload, stock_members(header, payload), {}, {})
            if rebuilt != original:
                raise ValueError('Unchanged reconstruction differs from the stock bytes')
            report['stock_rebuild_byte_identical'] = True
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, ZlibError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
