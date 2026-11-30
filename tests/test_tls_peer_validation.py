import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'


def load_tool(name):
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ToolContractTests(unittest.TestCase):
    def test_custom_policy_requires_local_mtls(self):
        result = subprocess.run([sys.executable, str(TOOLS / 'build_ce_usb.py'),
                                 '--compiler', sys.executable, 'dummy-output',
                                 '--custom-peer-validation', 'registered-key'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('--custom-peer-validation requires --local-mtls-test', result.stderr)

    def test_build_cli_exposes_policies_and_key_filter(self):
        result = subprocess.run([sys.executable, str(TOOLS / 'build_ce_usb.py'), '--help'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        for flag in ('--custom-peer-validation', '--custom-key-type'):
            self.assertIn(flag, result.stdout)
        for choice in ('registered-key', 'ca-chain', 'extract-only', 'accept-any'):
            self.assertIn(choice, result.stdout)
        for choice in ('all', 'rsa', 'ecc'):
            self.assertIn(choice, result.stdout)

    def test_source_guard_and_error_text_are_exact(self):
        source = (ROOT / 'src/ce/ce_aa_tls.c').read_text(encoding='utf-8')
        self.assertIn('#ifndef I30_CUSTOM_PEER_VALIDATION\n#define I30_CUSTOM_PEER_VALIDATION 0\n#endif',
                      source)
        self.assertIn('#error "Custom peer validation requires local mTLS profile"', source)
        self.assertIn('return BR_ERR_X509_NOT_TRUSTED;', source)
        self.assertIn('static const br_x509_class custom_validator = {', source)
        self.assertIn('I30_PEER_ACCEPT_ANY', source)
        self.assertIn('I30_TLS_DIAG authentication=ACCEPTED_UNVERIFIED', source)
        self.assertIn('I30_TLS_DIAG authentication=NOT_TRUSTED', source)
        self.assertIn('I30_TLS_DIAG leaf.decoder_error=', source)
        self.assertIn('if (!cv->leaf_valid)', source)

    def test_public_credentials_contract_covers_all_registered_keys(self):
        example = (ROOT / 'src/ce/tls_creds.example.h').read_text(encoding='utf-8')
        for symbol in ('I30_TEST_CLIENT_CHAIN', 'I30_TEST_CLIENT_KEY', 'I30_TEST_SERVER_KEY',
                       'I30_TEST_REGISTERED_KEYS', 'I30_TEST_CA_ANCHOR'):
            self.assertIn(symbol, example)
        for index in ('I30_TEST_KEY_RSA_A 0', 'I30_TEST_KEY_RSA_B 1', 'I30_TEST_KEY_ECC 2'):
            self.assertIn(index, example)

        manifest = ROOT / 'build/local-tls-fixtures/manifest.json'
        header = ROOT / 'src/ce/tls_creds.h'
        if not manifest.is_file() or not header.is_file():
            self.skipTest('locally generated throwaway fixtures are not present')
        manifest_data = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertEqual(manifest_data['registered_keys'],
                         ['I30_TEST_SERVER_KEY_A', 'I30_TEST_SERVER_KEY_B', 'I30_TEST_ECC_KEY'])
        self.assertIn('ca.der', manifest_data['sha256'])
        self.assertIn('reject-ca.der', manifest_data['sha256'])
        self.assertGreater((ROOT / 'build/local-tls-fixtures/oversized-server.der').stat().st_size, 8192)
        self.assertGreater((ROOT / 'build/local-tls-fixtures/deep-server-chain.pem').stat().st_size, 0)
        generated = header.read_text(encoding='utf-8')
        self.assertIn('const br_x509_trust_anchor I30_TEST_CA_ANCHOR', generated)
        self.assertIn('const br_x509_pkey I30_TEST_REGISTERED_KEYS', generated)


class CustomPeerValidationHarnessTests(unittest.TestCase):
    def setUp(self):
        self.emulate = load_tool('emulate_ce_usb')

    def run_policy(self, policy, key_type, outcomes, client=b'pinned-client-der'):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dll = root / 'i30usb.dll'
            dll.write_bytes(b'MZ')
            fixtures = root / 'fixtures'
            fixtures.mkdir()
            (fixtures / 'client.der').write_bytes(client)
            (fixtures / 'ca.pem').write_text('test CA', encoding='ascii')
            (root / 'abi.json').write_text(json.dumps({
                dll.name: {'custom_peer_validation': policy, 'custom_key_type': key_type,
                           'local_mtls_test': True,
                           'sha256': hashlib.sha256(dll.read_bytes()).hexdigest()}
            }), encoding='utf-8')

            context = object()

            class FakePeer:
                def __init__(self, outcome):
                    self.outcome = outcome

                def cipher(self):
                    return self.outcome['cipher']

                def getpeercert(self, binary_form=False):
                    return client if binary_form else None

            class FakeGuest:
                def __init__(self, path, files, ssl_context, *, clock=None):
                    self.path, self.files, self.context, self.clock = path, files, ssl_context, clock
                    outcome = outcomes.pop(0)
                    self.outcome = outcome
                    self.authenticated = outcome['authenticated']
                    self.peer_error = outcome.get('peer_error')
                    self.closed_gracefully = outcome['authenticated']
                    self.services = SimpleNamespace(channels=[])
                    self.peer = FakePeer(outcome)

                def attach(self):
                    return {'debug': list(self.outcome['debug'])}

            with mock.patch.object(self.emulate, 'local_mtls_context', return_value=context), \
                    mock.patch.object(self.emulate, 'TlsUsbClient', FakeGuest):
                result = self.emulate.test_custom_peer_validation(dll, 'openssl', fixtures)
            self.assertFalse(outcomes, 'all scripted handshake outcomes must be consumed')
            return result

    def success_outcome(self, policy, cipher, debug=(), clock=None):
        lines = [f'i30 CE TLS profile: CUSTOM_PEER_VALIDATION {policy.upper().replace("-", "_")}.',
                 *debug, 'i30 CE TLS sent leaf SHA-256: '
                 + hashlib.sha256(b'pinned-client-der').hexdigest(),
                 'i30 CE authenticated service discovery completed.']
        return {'authenticated': True, 'cipher': (cipher, 'TLSv1.2', 128), 'debug': lines}

    def rejection_outcome(self, policy, debug=()):
        lines = [f'i30 CE TLS profile: CUSTOM_PEER_VALIDATION {policy.upper().replace("-", "_")}.',
                 *debug, 'i30 CE TLS phone certificate chain has no trusted anchor.']
        return {'authenticated': False, 'peer_error': 'TLSV1_ALERT_UNKNOWN_CA', 'debug': lines}

    def test_registered_rsa_harness_covers_success_and_rejection(self):
        rsa = 'ECDHE-RSA-AES128-GCM-SHA256'
        outcomes = [
            self.success_outcome('registered-key', rsa,
                                 ['i30 CE TLS custom registered key index: 0',
                                  'i30 CE TLS custom validator deep copy preserved.']),
            self.success_outcome('registered-key', rsa,
                                 ['i30 CE TLS custom registered key index: 1']),
            self.rejection_outcome('registered-key'),
            self.rejection_outcome('registered-key'),
            self.rejection_outcome('registered-key',
                                   ['i30 CE TLS custom certificate rejected at chain index: 4']),
            self.rejection_outcome('registered-key',
                                   ['i30 CE TLS custom certificate rejected at chain index: 0']),
            self.success_outcome('registered-key', rsa),
            self.success_outcome('registered-key', rsa),
        ]
        report = self.run_policy('registered-key', 'rsa', outcomes)
        self.assertTrue(report['registered_rsa_a']['authenticated'])
        self.assertTrue(report['registered_rsa_b']['authenticated'])
        self.assertFalse(report['unregistered_key']['authenticated'])
        self.assertFalse(report['key_type_mismatch']['authenticated'])
        self.assertFalse(report['chain_depth_rejection']['authenticated'])
        self.assertFalse(report['certificate_bound_rejection']['authenticated'])
        self.assertTrue(report['unsynchronized_clock_registered_key']['authenticated'])
        self.assertTrue(report['session_reset_after_rejection']['authenticated'])
        self.assertIn('service discovery', report['real_tls_application_data'])

    def test_registered_ecc_and_type_mismatch(self):
        ecc = 'ECDHE-ECDSA-AES128-GCM-SHA256'
        outcomes = [
            self.success_outcome('registered-key', ecc,
                                 ['i30 CE TLS custom registered key index: 2']),
            self.rejection_outcome('registered-key'),
            self.success_outcome('registered-key', ecc),
        ]
        report = self.run_policy('registered-key', 'ecc', outcomes)
        self.assertEqual(report['registered_ecc']['negotiated_cipher'], ecc)
        self.assertFalse(report['key_type_mismatch']['authenticated'])
        self.assertTrue(report['session_reset_after_rejection']['authenticated'])

    def test_ca_chain_trust_and_untrusted_authority(self):
        rsa = 'ECDHE-RSA-AES128-GCM-SHA256'
        outcomes = [
            self.success_outcome('ca-chain', rsa,
                                 ['i30 CE TLS custom preserved key usages: 2']),
            self.rejection_outcome('ca-chain'),
            self.success_outcome('ca-chain', rsa,
                                 ['i30 CE TLS custom preserved key usages: 2']),
        ]
        report = self.run_policy('ca-chain', 'all', outcomes)
        self.assertTrue(report['trusted_ca']['authenticated'])
        self.assertFalse(report['untrusted_ca']['authenticated'])
        self.assertTrue(report['small_clock_skew_within_validity']['authenticated'])

    def test_extract_only_never_authenticates(self):
        outcomes = [{
            'authenticated': False,
            'peer_error': 'TLSV1_ALERT_UNKNOWN_CA',
            'debug': [
                'i30 CE TLS profile: CUSTOM_PEER_VALIDATION EXTRACT_ONLY.',
                'i30 CE TLS custom EXTRACT_ONLY leaf SHA-256: ' + '00' * 32,
                'i30 CE TLS custom EXTRACT_ONLY did not authenticate the peer.',
            ],
        }]
        report = self.run_policy('extract-only', 'all', outcomes)
        self.assertFalse(report['extract_only']['authenticated'])
        self.assertFalse(report['extract_only']['mutual_tls'])
        self.assertTrue(report['real_tls_application_data'].startswith('not attempted'))
        self.assertEqual(report['policy'], 'extract-only')

    def test_accept_any_parses_key_without_authenticating_chain(self):
        rsa = 'ECDHE-RSA-AES128-GCM-SHA256'
        ecc = 'ECDHE-ECDSA-AES128-GCM-SHA256'
        diag = ['I30_TLS_DIAG policy=ACCEPT_ANY', 'I30_TLS_DIAG key.type=RSA',
                'I30_TLS_DIAG rsa.modulus_bits=2048', 'I30_TLS_DIAG rsa.exponent_len=3',
                'I30_TLS_DIAG public_key.sha256=' + '11' * 32,
                'I30_TLS_DIAG cert_der.sha256=' + '22' * 32,
                'I30_TLS_DIAG authentication=ACCEPTED_UNVERIFIED']
        outcomes = [
            self.success_outcome('accept-any', rsa, diag),
            self.success_outcome('accept-any', ecc,
                                 ['I30_TLS_DIAG policy=ACCEPT_ANY', 'I30_TLS_DIAG key.type=EC',
                                  'I30_TLS_DIAG ec.curve_id=1', 'I30_TLS_DIAG ec.point_len=65',
                                  'I30_TLS_DIAG authentication=ACCEPTED_UNVERIFIED']),
            self.rejection_outcome('accept-any',
                                   ['I30_TLS_DIAG cert.der_len=9000',
                                    'I30_TLS_DIAG chain_count=1',
                                    'I30_TLS_DIAG leaf.parse=0',
                                    'I30_TLS_DIAG leaf.decoder_error=46',
                                    'I30_TLS_DIAG authentication=NOT_TRUSTED']),
            self.rejection_outcome('accept-any',
                                   ['I30_TLS_DIAG cert.index=4',
                                    'I30_TLS_DIAG chain_count=5',
                                    'I30_TLS_DIAG authentication=NOT_TRUSTED']),
        ]
        report = self.run_policy('accept-any', 'all', outcomes)
        self.assertTrue(report['unregistered_rsa']['authenticated'])
        self.assertTrue(report['unregistered_ecc']['authenticated'])
        self.assertFalse(report['certificate_bound_rejection']['authenticated'])
        self.assertFalse(report['chain_depth_rejection']['authenticated'])
        self.assertEqual(report['policy'], 'accept-any')
        self.assertIn('service discovery', report['real_tls_application_data'])
        all_diagnostics = [entry for value in report.values() if isinstance(value, dict)
                           for entry in value.get('diagnostics', [])]
        self.assertTrue(all_diagnostics)
        forbidden = ('private', 'secret', 'BEGIN RSA PRIVATE KEY', 'BEGIN PRIVATE KEY')
        for entry in all_diagnostics:
            self.assertFalse(any(token.lower() in entry.lower() for token in forbidden), entry)


if __name__ == '__main__':
    unittest.main()
