#!/usr/bin/env python3
"""Generate or convert credentials for the isolated local TLS test profiles.

The output header is intentionally ignored by Git. It contains only locally
generated or externally supplied test material and must never be enrolled in
the production AARE credential set. DER-to-C formatting follows BearSSL 0.6
brssl chain/skey/ta output conventions. External PEM input must be a leaf-first
certificate chain and a matching unencrypted PKCS#1 or PKCS#8 RSA private key.
"""

import argparse
import base64
import binascii
import json
import re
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

    def peek(self):
        if self.pos >= len(self.data):
            raise ValueError('unexpected end of DER input')
        return self.data[self.pos]

    def tlv_raw(self, expected=None):
        start = self.pos
        value = self.tlv(expected)
        return self.data[start:self.pos], value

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


def pem_der_blocks(data, label):
    begin = b'-----BEGIN ' + label.encode('ascii') + b'-----'
    end = b'-----END ' + label.encode('ascii') + b'-----'
    pattern = re.compile(re.escape(begin) + rb'\s*(.*?)\s*' + re.escape(end), re.S)
    blocks = []
    for match in pattern.finditer(data):
        encoded = re.sub(rb'\s+', b'', match.group(1))
        try:
            blocks.append(base64.b64decode(encoded, validate=True))
        except (ValueError, binascii.Error) as error:
            raise ValueError(f'invalid base64 in {label.decode("ascii")} PEM block') from error
    return blocks


def certificate_chain_pem(path):
    """Read one or more DER certificates in leaf-to-intermediate order."""
    data = Path(path).read_bytes()
    certificates = pem_der_blocks(data, 'CERTIFICATE')
    if not certificates:
        raise ValueError('--cert-pem contains no CERTIFICATE blocks')
    if len(certificates) > 4:
        raise ValueError('--cert-pem supports at most 4 certificates (CUSTOM_CHAIN_MAX)')
    for index, der in enumerate(certificates):
        outer = DerReader(der)
        body = DerReader(outer.tlv(0x30))
        if outer.pos != len(outer.data):
            raise ValueError(f'certificate {index} has trailing DER data')
        body.tlv(0x30)  # TBSCertificate
        body.tlv(0x30)  # signatureAlgorithm
        if not body.tlv(0x03) or body.pos != len(body.data):
            raise ValueError(f'certificate {index} has an invalid signature field')
    return certificates


def rsa_private_key_pem(path):
    """Read a PKCS#1 or unencrypted PKCS#8 RSA private key."""
    data = Path(path).read_bytes()
    traditional = pem_der_blocks(data, 'RSA PRIVATE KEY')
    if len(traditional) > 1:
        raise ValueError('--key-pem contains more than one RSA PRIVATE KEY')
    if traditional:
        return rsa_private_components(traditional[0])
    if b'-----BEGIN ENCRYPTED PRIVATE KEY-----' in data:
        raise ValueError('encrypted private keys are not supported')
    pkcs8 = pem_der_blocks(data, 'PRIVATE KEY')
    if len(pkcs8) != 1:
        raise ValueError('--key-pem must contain one PKCS#8 PRIVATE KEY or PKCS#1 RSA PRIVATE KEY')
    outer = DerReader(pkcs8[0])
    info = DerReader(outer.tlv(0x30))
    if outer.pos != len(outer.data) or info.integer() != 0:
        raise ValueError('invalid PKCS#8 private key wrapper')
    algorithm = DerReader(info.tlv(0x30))
    if algorithm.tlv(0x06) != bytes.fromhex('2a864886f70d010101'):
        raise ValueError('only rsaEncryption PKCS#8 keys are supported')
    if algorithm.pos < len(algorithm.data):
        algorithm.tlv(0x05)  # NULL parameters
    if algorithm.pos != len(algorithm.data):
        raise ValueError('unexpected PKCS#8 algorithm parameters')
    inner = info.tlv(0x04)
    if info.pos != len(info.data):
        raise ValueError('trailing data in PKCS#8 private key')
    return rsa_private_components(inner)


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


def rsa_public_components(spki):
    body = DerReader(spki)
    algorithm = body.tlv(0x30)
    if not algorithm:
        raise ValueError('empty RSA algorithm identifier')
    bits = body.tlv(0x03)
    if body.pos != len(body.data) or not bits or bits[0]:
        raise ValueError('invalid RSA subject public key')
    key = DerReader(bits[1:])
    sequence = DerReader(key.tlv(0x30))
    if key.pos != len(key.data):
        raise ValueError('trailing RSA public key data')
    return {'n': integer_bytes(sequence.integer()), 'e': integer_bytes(sequence.integer())}


def ec_public_point(spki):
    body = DerReader(spki)
    body.tlv(0x30)
    bits = body.tlv(0x03)
    if body.pos != len(body.data) or not bits or bits[0]:
        raise ValueError('invalid EC subject public key')
    point = bits[1:]
    if len(point) < 2 or point[0] != 0x04 or len(point) % 2 != 1:
        raise ValueError('unsupported EC point format')
    return point


def certificate_anchor(der):
    """Extract the CA subject DN and public key in BearSSL trust-anchor form."""
    outer = DerReader(der)
    certificate = DerReader(outer.tlv(0x30))
    if outer.pos != len(outer.data):
        raise ValueError('trailing data after certificate')
    tbs = DerReader(certificate.tlv(0x30))
    if tbs.peek() == 0xa0:
        tbs.tlv(0xa0)
    tbs.tlv(0x02)
    tbs.tlv(0x30)
    tbs.tlv(0x30)
    tbs.tlv(0x30)
    subject_raw, _ = tbs.tlv_raw(0x30)
    spki = tbs.tlv(0x30)
    return {'dn': subject_raw, 'key': rsa_public_components(spki)}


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


def c_rsa_key(name, key):
    return '\n'.join((
        c_array(f'{name}_N', key['n']),
        c_array(f'{name}_E', key['e']),
        f'static const br_rsa_public_key {name}_RSA = {{',
        f'\t{name}_N, sizeof {name}_N,',
        f'\t{name}_E, sizeof {name}_E',
        '};',
    ))


def render_header(client_chain, client_key, server_keys, ca_anchor, ecc_public):
    rsa_a = c_rsa_key('I30_TEST_SERVER_KEY_A', server_keys['server'])
    rsa_b = c_rsa_key('I30_TEST_SERVER_KEY_B', server_keys['other-server'])
    ca_key = c_rsa_key('I30_TEST_CA_KEY', ca_anchor['key'])
    certificate_blocks, chain_entries = [], []
    for index, der in enumerate(client_chain):
        name = f'I30_TEST_CLIENT_CERT_{index}'
        certificate_blocks.append(c_certificate(name, der))
        chain_entries.append(f'\t{{ {name}, sizeof {name} }}')
    blocks = [
        '#ifndef I30_TLS_CREDS_H',
        '#define I30_TLS_CREDS_H',
        '',
        '#include "bearssl.h"',
        '',
        '#define I30_LOCAL_TEST_CREDS 1',
        '',
        '/* Locally generated or converted test material; never enroll in AARE. */',
        f'#define I30_TEST_CLIENT_CHAIN_LEN {len(client_chain)}U',
        '',
        '#define I30_TEST_KEY_RSA_A 0',
        '#define I30_TEST_KEY_RSA_B 1',
        '#define I30_TEST_KEY_ECC 2',
        '#define I30_TEST_REGISTERED_KEY_COUNT 3U',
        '',
        *certificate_blocks,
        'const br_x509_certificate I30_TEST_CLIENT_CHAIN[I30_TEST_CLIENT_CHAIN_LEN] = {',
        *chain_entries,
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
        rsa_a,
        'const br_rsa_public_key I30_TEST_SERVER_KEY = I30_TEST_SERVER_KEY_A_RSA;',
        '',
        rsa_b,
        '',
        c_array('I30_TEST_ECC_KEY_Q', ecc_public),
        'static const br_x509_pkey I30_TEST_ECC_KEY = {',
        '\tBR_KEYTYPE_EC,',
        '\t{ .ec = { BR_EC_secp256r1, I30_TEST_ECC_KEY_Q, sizeof I30_TEST_ECC_KEY_Q } }',
        '};',
        '',
        'const br_x509_pkey I30_TEST_REGISTERED_KEYS[I30_TEST_REGISTERED_KEY_COUNT] = {',
        '\t{ BR_KEYTYPE_RSA, { I30_TEST_SERVER_KEY_A_RSA } },',
        '\t{ BR_KEYTYPE_RSA, { I30_TEST_SERVER_KEY_B_RSA } },',
        '\tI30_TEST_ECC_KEY',
        '};',
        '',
        c_array('I30_TEST_CA_DN', ca_anchor['dn']),
        ca_key,
        'const br_x509_trust_anchor I30_TEST_CA_ANCHOR = {',
        '\t{ I30_TEST_CA_DN, sizeof I30_TEST_CA_DN },',
        '\tBR_X509_TA_CA,',
        '\t{ BR_KEYTYPE_RSA, { I30_TEST_CA_KEY_RSA } }',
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
    parser.add_argument('--cert-pem', type=Path,
                        help='External client certificate chain (leaf first) for ACCEPT_ANY builds')
    parser.add_argument('--key-pem', type=Path,
                        help='External PKCS#1 or unencrypted PKCS#8 RSA client private key')
    parser.add_argument('--force', action='store_true', help='Replace existing fixtures and header')
    args = parser.parse_args()
    if (args.cert_pem is None) != (args.key_pem is None):
        parser.error('--cert-pem and --key-pem must be supplied together')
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
    alternate_names = '\n'.join(f'DNS.{index + 1} = i{index:03d}.i30-local-mtls.test'
                                for index in range(400))
    oversized_ext = config('oversized.ext', f'''
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=@alt_names

[alt_names]
{alternate_names}
''')

    def key_and_request(name, subject, ec=False):
        if ec:
            run('req', '-new', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                '-nodes', '-sha256', '-subj', subject,
                '-keyout', fixtures / f'{name}-key.pem', '-out', fixtures / f'{name}.csr')
        else:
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

    def request_from_key(name, key, subject):
        run('req', '-new', '-key', fixtures / key, '-nodes', '-subj', subject,
            '-out', fixtures / f'{name}.csr')

    key_and_request('ca', '/CN=i30 local mTLS test CA')
    sign_request('ca', ca_ext)
    for name, subject in (
            ('server', '/CN=i30-local-mtls.test'),
            ('client', '/CN=i30 local mTLS test head unit'),
            ('other-server', '/CN=i30-local-mtls.test'),
            ('unregistered-server', '/CN=i30-local-mtls.test')):
        key_and_request(name, subject)
        sign_request(name, client_ext if name == 'client' else server_ext, 'ca')
    key_and_request('ecc-server', '/CN=i30-local-mtls.test', ec=True)
    sign_request('ecc-server', server_ext, 'ca')
    key_and_request('reject-ca', '/CN=i30 local mTLS reject CA')
    sign_request('reject-ca', ca_ext)
    key_and_request('reject-server', '/CN=i30-local-mtls.test')
    sign_request('reject-server', server_ext, 'reject-ca')

    # Boundary fixtures: a five-certificate presented chain and a leaf larger
    # than CUSTOM_CERT_MAX. Both reuse the registered RSA A public key so only
    # the validator's structural limits can cause rejection.
    deep_authorities = ('deep-ca-1', 'deep-ca-2', 'deep-ca-3', 'deep-ca-4')
    for index, name in enumerate(deep_authorities):
        key_and_request(name, f'/CN=i30 local mTLS deep CA {index + 1}')
        sign_request(name, ca_ext, 'ca' if index == 0 else deep_authorities[index - 1])
    request_from_key('deep-server', 'server-key.pem', '/CN=i30-local-mtls.test')
    sign_request('deep-server', server_ext, deep_authorities[-1])
    (fixtures / 'deep-server-chain.pem').write_bytes(b''.join(
        (fixtures / f'{name}.pem').read_bytes()
        for name in ('deep-server', *reversed(deep_authorities))))

    request_from_key('oversized-server', 'server-key.pem', '/CN=i30-local-mtls.test')
    sign_request('oversized-server', oversized_ext, 'ca')

    names = ('ca', 'server', 'client', 'other-server', 'unregistered-server',
             'ecc-server', 'reject-ca', 'reject-server', *deep_authorities,
             'deep-server', 'oversized-server')
    for name in names:
        run('x509', '-in', fixtures / f'{name}.pem', '-outform', 'DER',
            '-out', fixtures / f'{name}.der')
    for name in ('client', 'server', 'other-server', 'unregistered-server', 'reject-server'):
        run('rsa', '-in', fixtures / f'{name}-key.pem', '-traditional',
            '-outform', 'DER', '-out', fixtures / f'{name}-key.der')

    if args.cert_pem is None:
        client_chain = [(fixtures / 'client.der').read_bytes()]
        client_key = rsa_private_components((fixtures / 'client-key.der').read_bytes())
        if client_key['n_bitlen'] != args.rsa_bits:
            raise ValueError('generated RSA key size is not the requested size')
        external = False
    else:
        client_chain = certificate_chain_pem(args.cert_pem.resolve(strict=True))
        client_key = rsa_private_key_pem(args.key_pem.resolve(strict=True))
        leaf_key = certificate_anchor(client_chain[0])['key']
        if leaf_key['n'] != client_key['n'] or leaf_key['e'] != client_key['e']:
            raise ValueError('external leaf certificate does not match the external RSA private key')
        if client_key['n_bitlen'] < 2048:
            raise ValueError('external RSA private key must be at least 2048 bits')
        # Keep the local harness pin aligned with the certificate embedded in the header.
        (fixtures / 'client.der').write_bytes(client_chain[0])
        external = True
    server_keys = {
        name: rsa_private_components((fixtures / f'{name}-key.der').read_bytes())
        for name in ('server', 'other-server')
    }
    if any(key['n_bitlen'] != args.rsa_bits for key in server_keys.values()):
        raise ValueError('generated RSA key size is not the requested size')
    ca_anchor = certificate_anchor((fixtures / 'ca.der').read_bytes())
    if len(ca_anchor['key']['n']) < 128:
        raise ValueError('CA public key unexpectedly small')
    ecc_spki = subprocess.check_output(
        [str(openssl), 'ec', '-in', str(fixtures / 'ecc-server-key.pem'),
         '-pubout', '-outform', 'DER'], timeout=30)
    ecc_public = ec_public_point(DerReader(ecc_spki).tlv(0x30))
    if len(ecc_public) != 65:
        raise ValueError('generated EC key is not prime256v1')
    header.write_text(render_header(client_chain, client_key, server_keys, ca_anchor, ecc_public),
                      encoding='ascii')

    manifest = {
        'purpose': 'isolated local TLS test profiles only; never enroll in AARE',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'openssl': subprocess.run([str(openssl), 'version'], check=True,
                                  capture_output=True, text=True).stdout.strip(),
        'rsa_bits': args.rsa_bits,
        'days': args.days,
        'header': str(header),
        'external_credentials': external,
        'external_certificate_sha256': [sha256(der).hexdigest() for der in client_chain] if external else [],
        'client_chain_len': len(client_chain),
        'private_key_components': sorted(client_key),
        'registered_keys': ['I30_TEST_SERVER_KEY_A', 'I30_TEST_SERVER_KEY_B', 'I30_TEST_ECC_KEY'],
        'sha256': {f'{name}.der': sha256((fixtures / f'{name}.der').read_bytes()).hexdigest()
                   for name in names},
    }
    (fixtures / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (subprocess.CalledProcessError, OSError, ValueError, binascii.Error) as error:
        print(f'error: {error}', file=sys.stderr)
        raise SystemExit(2)
