#!/usr/bin/env python3
"""Generate throwaway RSA credentials for the isolated local mTLS ARM profile.

The output header is intentionally ignored by Git. It contains only locally
generated test material and must never be enrolled in the production AARE
credential set. DER-to-C formatting follows BearSSL 0.6 brssl chain/skey/ta
output conventions.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURES = ROOT / 'build' / 'local-tls-fixtures'
DEFAULT_HEADER = ROOT / 'src' / 'ce' / 'tls_creds.h'


class DerReader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def tlv(self, expected=None):
        if self.pos >= len(self.data):
            raise ValueError('unexpected end of DER input')
        tag = self.data[self.pos]
        self.pos += 1
        if expected is not None and tag != expected:
            raise ValueError(f'DER tag 0x{tag:02x}, expected 0x{expected:02x}')
        if self.pos >= len(self.data):
            raise ValueError('missing DER length')
        first = self.data[self.pos]
        self.pos += 1
        if first < 0x80:
            length = first
        else:
            count = first & 0x7f
            if not count or count > 4 or self.pos + count > len(self.data):
                raise ValueError('invalid DER long-form length')
            length = int.from_bytes(self.data[self.pos:self.pos + count], 'big')
            self.pos += count
        if length > len(self.data) - self.pos:
            raise ValueError('DER value exceeds input')
        value = self.data[self.pos:self.pos + length]
        self.pos += length
        return value

    def integer(self):
        return int.from_bytes(self.tlv(0x02), 'big')


def integer_bytes(value):
    if value <= 0:
        raise ValueError('RSA integer must be positive')
    return value.to_bytes((value.bit_length() + 7) // 8, 'big')


def rsa_private_components(der):
    outer = DerReader(der)
    body = DerReader(outer.tlv(0x30))
    if outer.pos != len(outer.data):
        raise ValueError('trailing data after RSA private key')
    version = body.integer()
    if version != 0:
        raise ValueError('unsupported RSA private key version')
    values = [body.integer() for _ in range(8)]
    if body.pos != len(body.data):
        raise ValueError('trailing data in RSA private key body')
    _, modulus, exponent, _, prime1, prime2, exp1, exp2, coefficient = (version, *values)
    return {
        'n': integer_bytes(modulus),
        'e': integer_bytes(exponent),
        'p': integer_bytes(prime1),
        'q': integer_bytes(prime2),
        'dp': integer_bytes(exp1),
        'dq': integer_bytes(exp2),
        'iq': integer_bytes(coefficient),
        'n_bitlen': modulus.bit_length(),
    }


def c_array(name, data):
    lines = [f'static unsigned char {name}[] = {{']
    for start in range(0, len(data), 12):
        chunk = ', '.join(f'0x{byte:02X}' for byte in data[start:start + 12])
        lines.append(f'\t{chunk}' + (',' if start + 12 < len(data) else ''))
    lines.append('};')
    return '\n'.join(lines)


def c_certificate(name, certificate):
    return '\n'.join((
        c_array(name, certificate),
        f'static const br_x509_certificate {name}_OBJ[] = {{',
        f'\t{{ {name}, sizeof {name} }}',
        '};',
    ))


def render_header(client_der, client_key, server_key):
    blocks = [
        '#ifndef I30_TLS_CREDS_H',
        '#define I30_TLS_CREDS_H',
        '',
        '#include "bearssl.h"',
        '',
        '#define I30_LOCAL_TEST_CREDS 1',
        '',
        '/* Locally generated throwaway mTLS test material; never enroll in AARE. */',
        '#define I30_TEST_CLIENT_CHAIN_LEN 1U',
        '',
        c_certificate('I30_TEST_CLIENT_CERT_0', client_der),
        'const br_x509_certificate I30_TEST_CLIENT_CHAIN[I30_TEST_CLIENT_CHAIN_LEN] = {',
        '\t{ I30_TEST_CLIENT_CERT_0, sizeof I30_TEST_CLIENT_CERT_0 }',
        '};',
        '',
        c_array('I30_TEST_CLIENT_KEY_P', client_key['p']),
        c_array('I30_TEST_CLIENT_KEY_Q', client_key['q']),
        c_array('I30_TEST_CLIENT_KEY_DP', client_key['dp']),
        c_array('I30_TEST_CLIENT_KEY_DQ', client_key['dq']),
        c_array('I30_TEST_CLIENT_KEY_IQ', client_key['iq']),
        'const br_rsa_private_key I30_TEST_CLIENT_KEY = {',
        f'\t{client_key["n_bitlen"]}U,',
        '\tI30_TEST_CLIENT_KEY_P, sizeof I30_TEST_CLIENT_KEY_P,',
        '\tI30_TEST_CLIENT_KEY_Q, sizeof I30_TEST_CLIENT_KEY_Q,',
        '\tI30_TEST_CLIENT_KEY_DP, sizeof I30_TEST_CLIENT_KEY_DP,',
        '\tI30_TEST_CLIENT_KEY_DQ, sizeof I30_TEST_CLIENT_KEY_DQ,',
        '\tI30_TEST_CLIENT_KEY_IQ, sizeof I30_TEST_CLIENT_KEY_IQ',
        '};',
        '',
        c_array('I30_TEST_SERVER_KEY_N', server_key['n']),
        c_array('I30_TEST_SERVER_KEY_E', server_key['e']),
        'const br_rsa_public_key I30_TEST_SERVER_KEY = {',
        '\tI30_TEST_SERVER_KEY_N, sizeof I30_TEST_SERVER_KEY_N,',
        '\tI30_TEST_SERVER_KEY_E, sizeof I30_TEST_SERVER_KEY_E',
        '};',
        '',
        '#endif',
    ]
    return '\n'.join(blocks) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--openssl', type=Path, default=Path('openssl'))
    parser.add_argument('--fixture-dir', type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument('--header', type=Path, default=DEFAULT_HEADER)
    parser.add_argument('--rsa-bits', type=int, default=2048)
    parser.add_argument('--days', type=int, default=3650)
    parser.add_argument('--force', action='store_true', help='Replace existing fixtures and header')
    args = parser.parse_args()
    if args.rsa_bits < 2048 or args.rsa_bits % 8:
        parser.error('--rsa-bits must be at least 2048 and byte aligned')
    if args.days < 1:
        parser.error('--days must be positive')
    if not args.force and (args.fixture_dir.exists() or args.header.exists()):
        parser.error('fixtures or header already exist; pass --force to replace them')

    openssl = args.openssl.resolve(strict=True)
    fixtures = args.fixture_dir.resolve()
    header = args.header.resolve()
    fixtures.mkdir(parents=True, exist_ok=True)
    header.parent.mkdir(parents=True, exist_ok=True)

    def run(*command):
        subprocess.run([str(openssl), *map(str, command)], check=True,
                       capture_output=True, timeout=60)

    def config(name, body):
        path = fixtures / name
        path.write_text(body.strip() + '\n', encoding='ascii')
        return path

    ca_ext = config('ca.ext', '''
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
''')
    server_ext = config('server.ext', '''
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:i30-local-mtls.test
''')
    client_ext = config('client.ext', '''
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
''')

    def key_and_request(name, subject):
        run('req', '-new', '-newkey', f'rsa:{args.rsa_bits}', '-nodes', '-sha256',
            '-subj', subject, '-keyout', fixtures / f'{name}-key.pem',
            '-out', fixtures / f'{name}.csr')

    def sign_request(name, extension, issuer=None):
        command = ['x509', '-req', '-in', fixtures / f'{name}.csr', '-sha256',
                   '-days', args.days, '-extfile', extension, '-out', fixtures / f'{name}.pem']
        if issuer is None:
            command.extend(('-signkey', fixtures / f'{name}-key.pem'))
        else:
            command.extend(('-CA', fixtures / f'{issuer}.pem',
                            '-CAkey', fixtures / f'{issuer}-key.pem', '-CAcreateserial'))
        run(*command)

    key_and_request('ca', '/CN=i30 local mTLS test CA')
    sign_request('ca', ca_ext)
    for name, subject, extension in (
            ('server', '/CN=i30-local-mtls.test', server_ext),
            ('client', '/CN=i30 local mTLS test head unit', client_ext),
            ('other-server', '/CN=i30-local-mtls.test', server_ext)):
        key_and_request(name, subject)
        sign_request(name, extension, 'ca')
    key_and_request('reject-ca', '/CN=i30 local mTLS reject CA')
    sign_request('reject-ca', ca_ext)

    for name in ('ca', 'server', 'client', 'other-server', 'reject-ca'):
        run('x509', '-in', fixtures / f'{name}.pem', '-outform', 'DER',
            '-out', fixtures / f'{name}.der')
    for name in ('client', 'server', 'other-server'):
        run('rsa', '-in', fixtures / f'{name}-key.pem', '-traditional',
            '-outform', 'DER', '-out', fixtures / f'{name}-key.der')

    client_der = (fixtures / 'client.der').read_bytes()
    client_key = rsa_private_components((fixtures / 'client-key.der').read_bytes())
    server_key = rsa_private_components((fixtures / 'server-key.der').read_bytes())
    if client_key['n_bitlen'] != args.rsa_bits or server_key['n_bitlen'] != args.rsa_bits:
        raise ValueError('generated RSA key size is not the requested size')
    header.write_text(render_header(client_der, client_key, server_key), encoding='ascii')

    manifest = {
        'purpose': 'isolated local mTLS ARM profile only; never enroll in AARE',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'openssl': subprocess.run([str(openssl), 'version'], check=True,
                                  capture_output=True, text=True).stdout.strip(),
        'rsa_bits': args.rsa_bits,
        'days': args.days,
        'header': str(header),
        'client_chain_len': 1,
        'private_key_components': sorted(client_key),
        'sha256': {f'{name}.der': sha256((fixtures / f'{name}.der').read_bytes()).hexdigest()
                   for name in ('ca', 'server', 'client', 'other-server', 'reject-ca')},
    }
    (fixtures / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (subprocess.CalledProcessError, OSError, ValueError) as error:
        print(f'error: {error}', file=sys.stderr)
        raise SystemExit(2)
