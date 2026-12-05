"""Build a separate real-phone emulator image from the audited CE binaries."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from verify_gd13my_virtual_phone import PARTITION_OFFSET, PyFatFS, load_ce_candidate


REFERENCE_SHA256 = '04ef7839f7ac183344fa048cba777fb756e93797907f66b662b1e9a2b6ab20c1'


def image_sha256(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def prepare(reference, ce_build, output):
    if image_sha256(reference) != REFERENCE_SHA256:
        raise ValueError('Physical-phone reference SHA-256 mismatch')
    candidate = load_ce_candidate(ce_build)
    expected = {name: sha256(data).hexdigest() for name, data in candidate.items()}
    output.mkdir()
    image = output / 'candidate.img'
    with TemporaryDirectory(dir=output) as scratch:
        staged = Path(scratch) / image.name
        shutil.copyfile(reference, staged)
        with PyFatFS(str(staged), offset=PARTITION_OFFSET, preserve_case=True) as volume:
            for name, data in candidate.items():
                path = '/Application/NAVI/' + name
                volume.remove(path)
                volume.writebytes(path, data)
        with PyFatFS(str(staged), offset=PARTITION_OFFSET, read_only=True) as volume:
            for name, digest in expected.items():
                readback = volume.readbytes('/Application/NAVI/' + name)
                if sha256(readback).hexdigest() != digest:
                    raise ValueError(f'Physical candidate FAT readback mismatch: {name}')
        result = {
            'reference_sha256': REFERENCE_SHA256,
            'image_sha256': image_sha256(staged),
            'verified_guest_files': expected,
        }
        staged.rename(image)
    (output / 'image.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--ce-build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New directory for the separate image')
    args = parser.parse_args()
    print(prepare(args.reference, args.ce_build, args.output))


if __name__ == '__main__':
    main()
