"""Remove verified GD13MY APP leftovers from a new PC-only compact DiskA copy."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
from struct import unpack_from
from tempfile import TemporaryDirectory

from pyfatfs.PyFatFS import PyFatFS

from build_gd13my_app_archive import ARCHIVE_HASHES, ARCHIVE_NAMES, NAVI_PATH, validate_output_scope
from build_gd13my_diska import PARTITION_LBA, PARTITION_OFFSET, SECTOR_SIZE, SOURCE, VOLUME_SIZE
from verify_gd13my_app import read_archive


ADDITIONS = frozenset((NAVI_PATH + name).casefold() for name in (
    'i30aa.exe', 'i30nav.dll', 'i30usb.dll', 'i30ddraw.dll',
    'i30-aare-client.pem', 'i30-aare-client-key.pem',
))


def check_compact_image(path):
    if not path.is_file() or path.stat().st_size != PARTITION_OFFSET + VOLUME_SIZE:
        raise ValueError('Expected a regular compact DiskA image')
    with path.open('rb') as stream:
        mbr = stream.read(SECTOR_SIZE)
        if (mbr[-2:] != b'\x55\xaa' or mbr[450] != 0x0c or
                unpack_from('<II', mbr, 454) != (PARTITION_LBA, VOLUME_SIZE // SECTOR_SIZE)):
            raise ValueError('Unexpected compact DiskA partition layout')
        stream.seek(PARTITION_OFFSET)
        boot = stream.read(SECTOR_SIZE)
        sector, _, reserved, copies = unpack_from('<HBHB', boot, 11)
        sectors_per_fat, = unpack_from('<I', boot, 36)
        total = unpack_from('<H', boot, 19)[0] or unpack_from('<I', boot, 32)[0]
        if (sector != SECTOR_SIZE or total != VOLUME_SIZE // SECTOR_SIZE or
                copies != 2 or not reserved or not sectors_per_fat or
                reserved + copies * sectors_per_fat >= VOLUME_SIZE // SECTOR_SIZE or
                unpack_from('<H', boot, 22)[0] != 0 or boot[-2:] != b'\x55\xaa'):
            raise ValueError('Expected two bounded FAT32 tables')
        stream.seek(PARTITION_OFFSET + reserved * sector)
        length = sectors_per_fat * sector
        if stream.read(length) != stream.read(length):
            raise ValueError('DiskA FAT copies differ; audit both copies before removing any files')
    return mbr, boot


def audit(image, expected):
    with PyFatFS(str(image), offset=PARTITION_OFFSET, read_only=True) as fs:
        paths = list(fs.walk.files('/'))
        files = {path.casefold(): path for path in paths}
        if len(files) != len(paths) or files.keys() != expected.keys():
            raise ValueError('DiskA inventory differs from the verified rollback file set')
        for key, path in files.items():
            with fs.openbin(path, 'r') as stream:
                if file_digest(stream, 'sha256').hexdigest() != expected[key]:
                    raise ValueError(f'DiskA file differs from its verified APP member: {path}')
    return files


def member_digests(members):
    digests = {path.casefold(): file['sha256'] for path, file in members.items()}
    if len(digests) != len(members):
        raise ValueError('APP paths differ only by case')
    return digests


def clean_rollback(image, original, candidate, output):
    output = validate_output_scope(output)
    stock_sums, members = read_archive(original)
    if tuple(stock_sums[name]['sha256'] for name in ARCHIVE_NAMES) != ARCHIVE_HASHES or len(members) != 119:
        raise ValueError('Expected the audited GD13MY Korean .061 APP archive')
    _, candidate_members = read_archive(candidate)
    stock, candidate = member_digests(members), member_digests(candidate_members)
    if candidate.keys() != stock.keys() | ADDITIONS:
        raise ValueError('Candidate APP additions differ from the six known leftovers')

    source_headers = check_compact_image(image)
    expected = stock | {path: candidate[path] for path in ADDITIONS}
    audit(image, expected)

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / 'result'
        staging.mkdir()
        clean = staging / 'app.img'
        shutil.copyfile(image, clean)
        files = audit(clean, expected)
        removed = sorted(files[path] for path in ADDITIONS)
        with PyFatFS(str(clean), offset=PARTITION_OFFSET, preserve_case=True) as fs:
            for path in removed:
                fs.remove(path)
        if check_compact_image(clean) != source_headers:
            raise ValueError('Cleanup changed the compact DiskA MBR or primary boot record')
        audit(clean, stock)
        report = {'stock_members_verified': len(stock), 'removed': removed,
                  'disk': str(output / clean.name), 'scope': 'PC-only compact DiskA copy'}
        (staging / 'cleanup.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        staging.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path, help='Normal compact DiskA after official APP rollback')
    parser.add_argument('candidate', type=Path, help='Trusted 125-member APP archive used on that image')
    parser.add_argument('output', type=Path, help='New output directory below build/')
    parser.add_argument('--stock', type=Path, default=SOURCE, help='Official Korean .061 APP archive')
    args = parser.parse_args()
    try:
        print(json.dumps(clean_rollback(args.image, args.stock, args.candidate, args.output), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
