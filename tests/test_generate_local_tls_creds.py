import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'tools' / 'generate_local_tls_creds.py'
OPENSSL = Path(r'C:\Program Files\Git\usr\bin\openssl.exe')
if not OPENSSL.is_file():
    OPENSSL = Path(shutil.which('openssl') or 'openssl')


def load_tool():
    spec = importlib.util.spec_from_file_location('generate_local_tls_creds', TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExternalPemCredentialTests(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.material = self.root / 'external'
        self.material.mkdir()

    def run_openssl(self, *args):
        subprocess.run([str(OPENSSL), *map(str, args)], check=True,
                       capture_output=True, timeout=60)

    def make_chain(self):
        ext = self.material / 'ca.ext'
        ext.write_text('basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\n', encoding='ascii')
        self.run_openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-sha256', '-days', '2',
                         '-subj', '/CN=external test CA', '-keyout', self.material / 'ca.key',
                         '-out', self.material / 'ca.pem')
        self.run_openssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                         '-subj', '/CN=external test intermediate',
                         '-keyout', self.material / 'intermediate.key',
                         '-out', self.material / 'intermediate.csr')
        self.run_openssl('x509', '-req', '-in', self.material / 'intermediate.csr', '-sha256', '-days', '2',
                         '-extfile', ext, '-CA', self.material / 'ca.pem',
                         '-CAkey', self.material / 'ca.key', '-CAcreateserial',
                         '-out', self.material / 'intermediate.pem')
        self.run_openssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                         '-subj', '/CN=external test client',
                         '-keyout', self.material / 'leaf.key',
                         '-out', self.material / 'leaf.csr')
        client_ext = self.material / 'client.ext'
        client_ext.write_text('basicConstraints=critical,CA:FALSE\n'
                              'keyUsage=critical,digitalSignature\n'
                              'extendedKeyUsage=clientAuth\n', encoding='ascii')
        self.run_openssl('x509', '-req', '-in', self.material / 'leaf.csr', '-sha256', '-days', '2',
                         '-extfile', client_ext, '-CA', self.material / 'intermediate.pem',
                         '-CAkey', self.material / 'intermediate.key', '-CAcreateserial',
                         '-out', self.material / 'leaf.pem')
        chain = self.material / 'cert.pem'
        chain.write_bytes((self.material / 'leaf.pem').read_bytes() +
                          (self.material / 'intermediate.pem').read_bytes())
        self.run_openssl('pkcs8', '-topk8', '-nocrypt', '-in', self.material / 'leaf.key',
                         '-out', self.material / 'privkey-pkcs8.pem')
        self.run_openssl('rsa', '-in', self.material / 'leaf.key', '-traditional',
                         '-out', self.material / 'privkey-pkcs1.pem')
        return chain

    def test_external_chain_and_both_rsa_private_key_formats(self):
        chain = self.make_chain()
        certificates = self.tool.certificate_chain_pem(chain)
        self.assertEqual(len(certificates), 2)
        pkcs8 = self.tool.rsa_private_key_pem(self.material / 'privkey-pkcs8.pem')
        pkcs1 = self.tool.rsa_private_key_pem(self.material / 'privkey-pkcs1.pem')
        self.assertEqual(pkcs8, pkcs1)
        self.assertEqual(pkcs8['n_bitlen'], 2048)
        for field in ('n', 'p', 'q', 'dp', 'dq', 'iq'):
            self.assertTrue(pkcs8[field])
        leaf_key = self.tool.certificate_anchor(certificates[0])['key']
        self.assertEqual(leaf_key['n'], pkcs8['n'])
        self.assertEqual(leaf_key['e'], pkcs8['e'])

        fixtures = self.root / 'fixtures'
        header = self.root / 'tls_creds.h'
        result = subprocess.run([sys.executable, str(TOOL), '--openssl', str(OPENSSL),
                                 '--fixture-dir', str(fixtures), '--header', str(header),
                                 '--cert-pem', str(chain),
                                 '--key-pem', str(self.material / 'privkey-pkcs8.pem'),
                                 '--rsa-bits', '2048', '--days', '2', '--force'],
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        generated = header.read_text(encoding='ascii')
        example = (ROOT / 'src/ce/tls_creds.example.h').read_text(encoding='ascii')
        self.assertIn('#define I30_TEST_CLIENT_CHAIN_LEN 2U', generated)
        for name in ('I30_TEST_CLIENT_CHAIN', 'I30_TEST_CLIENT_KEY', 'I30_TEST_SERVER_KEY',
                     'I30_TEST_REGISTERED_KEYS', 'I30_TEST_CA_ANCHOR'):
            self.assertIn(name, generated)
            self.assertIn(name, example)
        self.assertIn('I30_TEST_CLIENT_CERT_0', generated)
        self.assertIn('I30_TEST_CLIENT_CERT_1', generated)
        self.assertNotIn('BEGIN PRIVATE KEY', generated)
        self.assertNotIn('BEGIN RSA PRIVATE KEY', generated)
        self.assertEqual((fixtures / 'client.der').read_bytes(), certificates[0])
        manifest = json.loads((fixtures / 'manifest.json').read_text(encoding='utf-8'))
        self.assertTrue(manifest['external_credentials'])
        self.assertEqual(manifest['client_chain_len'], 2)
        self.assertEqual(len(manifest['external_certificate_sha256']), 2)

        pkcs1_fixtures = self.root / 'fixtures-pkcs1'
        pkcs1_header = self.root / 'tls_creds_pkcs1.h'
        pkcs1_result = subprocess.run([sys.executable, str(TOOL), '--openssl', str(OPENSSL),
                                       '--fixture-dir', str(pkcs1_fixtures), '--header', str(pkcs1_header),
                                       '--cert-pem', str(chain),
                                       '--key-pem', str(self.material / 'privkey-pkcs1.pem'),
                                       '--rsa-bits', '2048', '--days', '2', '--force'],
                                      capture_output=True, text=True, timeout=300)
        self.assertEqual(pkcs1_result.returncode, 0, pkcs1_result.stdout + pkcs1_result.stderr)
        self.assertIn('#define I30_TEST_CLIENT_CHAIN_LEN 2U', pkcs1_header.read_text(encoding='ascii'))
        self.assertEqual((pkcs1_fixtures / 'client.der').read_bytes(), certificates[0])

    def test_chain_longer_than_runtime_limit_is_rejected(self):
        chain = self.make_chain()
        leaf = (self.material / 'leaf.pem').read_bytes()
        (self.material / 'too-long.pem').write_bytes(chain.read_bytes() + leaf + leaf + leaf)
        with self.assertRaisesRegex(ValueError, 'at most 4 certificates'):
            self.tool.certificate_chain_pem(self.material / 'too-long.pem')

    def test_generated_header_path_is_git_ignored(self):
        result = subprocess.run(
            ['git', '-c', 'safe.directory=*', 'check-ignore', 'src/ce/tls_creds.h'],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('src/ce/tls_creds.h', result.stdout)

    def test_mismatched_leaf_and_key_are_rejected(self):
        chain = self.make_chain()
        self.run_openssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                         '-subj', '/CN=other client',
                         '-keyout', self.material / 'other.key',
                         '-out', self.material / 'other.csr')
        with self.assertRaises(ValueError):
            self.tool.rsa_private_key_pem(self.material / 'leaf.pem')  # certificate, not a key
        result = subprocess.run([sys.executable, str(TOOL), '--openssl', str(OPENSSL),
                                 '--fixture-dir', str(self.root / 'mismatch-fixtures'),
                                 '--header', str(self.root / 'mismatch.h'),
                                 '--cert-pem', str(chain),
                                 '--key-pem', str(self.material / 'other.key'),
                                 '--rsa-bits', '2048', '--days', '2', '--force'],
                                capture_output=True, text=True, timeout=300)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('does not match the external RSA private key', result.stderr)


if __name__ == '__main__':
    unittest.main()
