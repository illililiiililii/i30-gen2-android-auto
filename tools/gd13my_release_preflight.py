"""Check the deployed APP trust prerequisites without copying credentials or starting recovery."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from build_gd13my_app_archive import ARCHIVE_NAMES
from build_gd13my_diska import app_files

NAVI = '/application/navi/'
FROZEN_HEADER = 'efa20d46c92f55880da05b2cc5a663c16762376e4c512947cfd893f42216a826'
FROZEN_VOLUME = '439fc51da7d0674953f952cbbbb5cf3031cbc5163fe7095f0b0f306864daae77'
PC_CAPACITY_PROFILES = {
    (FROZEN_HEADER, FROZEN_VOLUME): '6aee528',
    ('3e5ef99ac01bd44fad697a2ea097928d269933d030a75bc2105ae7bb47eb9513',
     '6eda3840f21cfcec8ac7dfe8982869001cf8e46af979dc09048910bd9f538a40'): 'renew-22',
    ('e9c2cefdd3d6ab25b0320ea46b5446ab3218a3f62e59d743a6024e5ef51b9f11',
     '472a7f67eb94c2f9bc3cd16a36c42432a1f8c9e244460b616408e51766a4962c'): 'renew-23',
    ('50026812ddf9f26662651e7af4ef19e599acc12fa3b91337702c323128a72b4e',
     '911a3f609d9ed447de766aaf1300854f8773aecab9709c24b5316ff07c5616c4'): 'renew-26',
    ('d02ccf5c318ebdadd542c1ef7bae75f9570807b775bbafb8a3cb3659dee857d5',
     'b71835d257cc3063d9610ec16087fbba2ebd2443ae1e3119723683d2abc93b29'): 'renew-27',
    # PC FAT32 control only. See GD13MY_RC28_GATE.md for device limitations.
    ('f024233d66df39fbfcd1bb9c4b1d467c0c0f71ff11d8d8a3ab2e3e77f822496b',
     '49860de6a02d05e87a7cb19d820c8e7ca5f731171ff4595498ff299cb377367a'): 'renew-28-rc1-pc-fat32',
    ('b4f7dce37a4a758a284a7ee2e51d473b2ad00685d9fc5b718f94b8d4e657df9b',
     '05571d6df59fccd77b73132c6bfa6c94962688819211811bdf177780ac075563'): 'renew-28-rc2-pc-fat32',
}


def embedded_bench_clock(members):
    # The clock switch can still be present even when its data file is missing.
    markers = (b'I30UTC01', '-i30clock'.encode('utf-16le'), 'i30-emu-utc.bin'.encode('utf-16le'))
    for path, blob in members.items():
        if path.endswith(('.exe', '.dll')) and any(marker in blob for marker in markers):
            yield path


def check(archive, at):
    payloads = [(archive / name).read_bytes() for name in ARCHIVE_NAMES]
    hashes = [sha256(data).hexdigest() for data in payloads]
    entries = list(app_files(*payloads))
    members = {name.casefold(): data for name, data in entries}
    failures = [f'PC clock helper embedded in {path}' for path in embedded_bench_clock(members)]
    certificate_dates = {}
    capacity_profile = PC_CAPACITY_PROFILES.get(tuple(hashes))
    if capacity_profile is None:
        failures.append('APP archive has no matching PC capacity qualification')
    if len(entries) != len(members):
        failures.append('APP archive has path collisions')

    def credential(stem):
        for extension in ('der', 'pem'):
            data = members.get(NAVI + 'i30-aare-' + stem + '.' + extension)
            if data is not None:
                return extension, data
        return None, None

    certificates = {}
    for stem in ('ca', 'client'):
        ext, data = credential(stem)
        if not data:
            failures.append(f'{stem} certificate missing from APP')
            continue
        try:
            cert = (x509.load_der_x509_certificate(data) if ext == 'der' else
                    x509.load_pem_x509_certificates(data)[0])
            certificates[stem] = cert
            certificate_dates[stem] = {'not_before': cert.not_valid_before_utc.isoformat(),
                                       'not_after': cert.not_valid_after_utc.isoformat()}
            if not cert.not_valid_before_utc <= at <= cert.not_valid_after_utc:
                failures.append(f'{stem} certificate has no validity at the supplied UTC time')
        except ValueError:
            failures.append(f'{stem} certificate cannot be decoded by this checker')

    pin = members.get(NAVI + 'i30-aare-peer-sha256.txt', b'')
    if not re.fullmatch(rb'[0-9a-fA-F]{64}', pin.strip()) or len(pin) > 67:
        failures.append('approved peer SHA-256 pin missing or malformed in APP')
    ext, key = credential('client-key')
    if not key:
        failures.append('client key missing from APP')
    elif 'client' in certificates:
        try:
            key_value = (serialization.load_der_private_key(key, password=None) if ext == 'der' else
                         serialization.load_pem_private_key(key, password=None))
            pub = certificates['client'].public_key()
            context = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            if key_value.public_key().public_bytes(*context) != pub.public_bytes(*context):
                failures.append('APP client certificate and key do not pair')
        except (ValueError, TypeError):
            failures.append('APP client key cannot be verified by this checker')
    for entry in ('/i30auto.opt', '/i30boot.opt', '/i30-aa-usb-pending.opt',
                  '/i30-aa-safe.opt', NAVI + 'i30-emu-utc.bin'):
        if entry in members:
            failures.append(f'unexpected deployable startup or host clock setting: {entry}')
    return {
        'archive': dict(zip(ARCHIVE_NAMES, hashes)),
        'app_count': len(members),
        'pc_capacity_profile': capacity_profile,
        'certificates': certificate_dates,
        'failures': failures,
        'physical_installation': 'HOLD',
        'physical_rtc_and_peer_enrolment': 'UNKNOWN',
        'approved_independent_recovery_on_target': 'UNKNOWN',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--at', type=datetime.fromisoformat, help='UTC ISO timestamp, defaults to current UTC')
    args = parser.parse_args()
    at = args.at or datetime.now(timezone.utc)
    if at.utcoffset() is None:
        parser.error('--at must include a UTC offset')
    result = check(args.archive, at)
    print(json.dumps(result, indent=2))
    return 2 if result['failures'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
