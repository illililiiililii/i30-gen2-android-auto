"""Read .061 emergency-journal file contents without assuming its TFAT root is mountable."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from pyfatfs.PyFatFS import PyFatFS
from build_gd13my_diska import app_files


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
                scope='file content at observed clusters only; directory reachability requires a cold boot')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('stock', type=Path)
    for member in ('application_cluster', 'shared_cluster', 'model_cluster'):
        parser.add_argument(member, type=int)
    result = audit(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(result['matching'] != result['expected'] or bool(result['extra'])))
