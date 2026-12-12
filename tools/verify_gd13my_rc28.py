"""Rebuild a held RC APP in memory and compare both blobs to the OEM stage."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from build_gd13my_app_archive import ARCHIVE_NAMES, app_files, assemble, stock_members
from gd13my_release_preflight import PC_CAPACITY_PROFILES, embedded_bench_clock

RC1 = ('f024233d66df39fbfcd1bb9c4b1d467c0c0f71ff11d8d8a3ab2e3e77f822496b',
       '49860de6a02d05e87a7cb19d820c8e7ca5f731171ff4595498ff299cb377367a')

RC2 = ('b4f7dce37a4a758a284a7ee2e51d473b2ad00685d9fc5b718f94b8d4e657df9b',
       '05571d6df59fccd77b73132c6bfa6c94962688819211811bdf177780ac075563')


def archive(path):
    return tuple((path / name).read_bytes() for name in ARCHIVE_NAMES)


def hashes(blobs):
    return tuple(sha256(data).hexdigest() for data in blobs)


def reproduce(stock, renew27, device, expected):
    source = archive(stock)
    original = stock_members(*source)
    prior = archive(renew27)
    if PC_CAPACITY_PROFILES.get(hashes(prior)) != 'renew-27':
        raise ValueError('Wrong renew-27 input')
    previous = dict(app_files(*prior))
    patches = {name: previous[name] for name in original if original[name] != previous[name]}
    # Never inherit the old client credentials or experimental switch files.
    provider = '/Application/NAVI/i30ddraw.dll'
    additions = {provider: previous[provider]}
    abi = json.loads((device / 'abi.json').read_bytes())
    for name in ('i30aa.exe', 'i30nav.dll', 'i30usb.dll'):
        data = (device / name).read_bytes()
        if not abi[name].get('device_build') or sha256(data).hexdigest() != abi[name]['sha256']:
            raise ValueError(f'Unverified device artifact {name}')
        additions['/Application/NAVI/' + name] = data
    if len(patches) != 11 or list(embedded_bench_clock({**patches, **additions})):
        raise ValueError('Unexpected patch set or embedded clock helper')
    result = tuple(assemble(*source, original, patches, additions))
    if hashes(result) != expected:
        raise ValueError('Rebuilt APP differs from selected RC')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for directory in ('stock', 'renew27', 'device', 'candidate'):
        parser.add_argument(directory, type=Path)
    parser.add_argument('--rc', choices=('1', '2'), required=True)
    args = parser.parse_args()
    rebuilt = reproduce(args.stock, args.renew27, args.device, RC2 if args.rc == "2" else RC1)
    if rebuilt != archive(args.candidate):
        raise ValueError('Staged APP differs from rebuilt RC')
    print('Exact PC reconstruction only. No phone credentials. Physical installation HOLD.')
