"""Read .061 emergency-journal file contents without assuming its TFAT root is mountable."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from fs.errors import FSError
from pyfatfs.PyFatFS import PyFatFS
from pyfatfs._exceptions import PyFATException
from build_gd13my_diska import app_files


def read_sectors(stream, lba, count=1):
    stream.seek(lba * 512)
    data = stream.read(count * 512)
    if len(data) != count * 512:
        raise ValueError(f'Short image read at relative LBA {lba}')
    return data


def audit_tfat(image, baseline, journal):
    """Locate root sectors backed by the journal and by the prior image."""
    with image.open('rb') as restored, baseline.open('rb') as original:
        before = read_sectors(original, 0)
        after = read_sectors(restored, 0)
        if before[510:] != b'\x55\xaa' or after[510:] != b'\x55\xaa':
            raise ValueError('Expected valid MBR signatures')
        start, length = unpack_from('<II', after, 454)
        bpb = read_sectors(restored, start)
        if not start or bpb[82:90] != b'TFAT32  ' or bpb[16] != 2 or unpack_from('<H', bpb, 11)[0] != 512:
            raise ValueError('Expected the recovered 512-byte TFAT32 volume with two FATs')
        reserved = unpack_from('<H', bpb, 14)[0]
        sectors_per_cluster = bpb[13]
        fat_sectors, _, _, root = unpack_from('<IHHI', bpb, 36)
        if not sectors_per_cluster or not 0 < reserved + 2 * fat_sectors < length:
            raise ValueError('Invalid TFAT data geometry')
        fat = read_sectors(restored, start + reserved, fat_sectors)
        mirror = read_sectors(restored, start + reserved + fat_sectors, fat_sectors)
        data_lba = start + reserved + 2 * fat_sectors
        data_clusters = (start + length - data_lba) // sectors_per_cluster
        base = journal['media']['disk_start_lba']
        ranges = journal['overlay_lba_ranges']
        root_clusters = []
        cluster = root
        seen = set()
        while cluster < 0x0ffffff8:
            if not 2 <= cluster < data_clusters + 2 or cluster >= len(fat) // 4 or cluster in seen:
                raise ValueError(f'Invalid TFAT root chain at cluster {cluster}')
            seen.add(cluster)
            first = data_lba + (cluster - 2) * sectors_per_cluster
            unrestored = []
            for lba in range(first, first + sectors_per_cluster):
                if not any(lo <= base + lba <= hi for lo, hi in ranges):
                    old = read_sectors(original, lba)
                    restored_sector = read_sectors(restored, lba)
                    unrestored.append(dict(lba=lba, matches_baseline=restored_sector == old,
                                           first_16_bytes=restored_sector[:16].hex()))
            root_clusters.append(dict(cluster=cluster, first_lba=first, outside_journal=unrestored))
            cluster = unpack_from('<I', fat, cluster * 4)[0] & 0x0fffffff

    return dict(before_mbr_type=before[450], before_partition=unpack_from('<II', before, 454),
                after_mbr_type=after[450], after_partition=(start, length),
                other_partitions_match=before[462:510] == after[462:510],
                fat_equal=fat == mirror, fat0_cluster_1=f'{unpack_from("<I", fat, 4)[0]:#010x}',
                sectors_per_cluster=sectors_per_cluster, root_clusters=root_clusters,
                writes=journal['media']['write_outcomes'])


def root_loader_matches(fs, expected):
    """Verify the stock loader through the original root, before any forensic traversal."""
    directory = next((name for name in fs.listdir('/') if name.casefold() == 'application'), None)
    if directory is None or not fs.isdir('/' + directory):
        return False
    parent = '/' + directory
    name = next((name for name in fs.listdir(parent) if name.casefold() == 'ucomh_new.exe'), None)
    if name is None or not fs.isfile(parent + '/' + name):
        return False
    data = fs.readbytes(parent + '/' + name)
    return (len(data), sha256(data).digest()) == expected['/application/ucomh_new.exe']


def audit(image, stock, application_cluster, shared_cluster, model_cluster):
    expected = {}
    for path, data in app_files((stock / 'APP.hdr').read_bytes(), (stock / 'APP.spd.000').read_bytes()):
        expected[path.casefold()] = (len(data), sha256(data).digest())
    actual = {}
    with image.open('rb') as stream:
        first_lba, sectors = unpack_from('<II', stream.read(512), 454)
        offset = first_lba * 512
        stream.seek(offset)
        boot = stream.read(512)
        sector_size = unpack_from('<H', boot, 11)[0]
        cluster_size = sector_size * boot[13]
        fat_size = unpack_from('<I', boot, 36)[0]
        data_start = offset + sector_size * (unpack_from('<H', boot, 14)[0] + boot[16] * fat_size)
        stream.seek(data_start + (model_cluster - 2) * cluster_size)
        model_size = expected['/model.bin'][0]
        if model_size > cluster_size:
            raise ValueError('Model extends past the observed cluster')
        actual['/model.bin'] = (model_size, sha256(stream.read(model_size)).digest())
    with PyFatFS(str(image), offset=offset, read_only=True) as fs:
        try:
            loader_matches = root_loader_matches(fs, expected)
        except (FSError, PyFATException):
            loader_matches = None
        for name, cluster in (('application', application_cluster), ('shared', shared_cluster)):
            # Change only the reader's traversal start. Never rewrite a TFAT directory.
            fs.fs.bpb_header['BPB_RootClus'] = cluster
            fs.fs.parse_root_dir()
            for path in fs.walk.files():
                content = fs.readbytes(path)
                actual['/' + name + path.casefold()] = (len(content), sha256(content).digest())
    return dict(first_lba=first_lba, sectors=sectors, expected=len(expected),
                matching=sum(actual.get(n) == digest for n, digest in expected.items()),
                missing=sorted(expected.keys() - actual.keys()), extra=sorted(actual.keys() - expected.keys()),
                mismatch=sorted(n for n in expected.keys() & actual.keys() if expected[n] != actual[n]),
                stock_loader_matches_from_root=loader_matches,
                scope='host evidence; stock loader execution still requires a cold boot')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('stock', type=Path)
    for member in ('application_cluster', 'shared_cluster', 'model_cluster'):
        parser.add_argument(member, type=int)
    parser.add_argument('--baseline', type=Path, help='Full DiskA source image before recovery')
    parser.add_argument('--journal-report', type=Path, help='OEM bench RAM write report')
    parser.add_argument('--require-loader', action='store_true',
                        help='Also require the official loader bytes to be reachable from the original root')
    args = parser.parse_args()
    if bool(args.baseline) != bool(args.journal_report):
        parser.error('--baseline and --journal-report must be used together')
    result = audit(args.image, args.stock, args.application_cluster, args.shared_cluster, args.model_cluster)
    if args.baseline:
        result['tfat'] = audit_tfat(args.image, args.baseline, json.loads(args.journal_report.read_bytes()))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(result['matching'] != result['expected'] or bool(result['extra'])
                         or (args.require_loader and not result['stock_loader_matches_from_root'])))
