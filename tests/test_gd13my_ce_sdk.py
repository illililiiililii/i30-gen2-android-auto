import json
from pathlib import Path
from types import SimpleNamespace
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_ce_sdk_probes import audit


def fake_pe(imports, machine=0x1c2):
    return SimpleNamespace(
        FILE_HEADER=SimpleNamespace(Machine=machine),
        OPTIONAL_HEADER=SimpleNamespace(Magic=0x10b, Subsystem=9, MajorSubsystemVersion=6,
                                        MinorSubsystemVersion=0, AddressOfEntryPoint=0x1001),
        is_dll=lambda: False,
        get_section_by_rva=lambda entry: SimpleNamespace(IMAGE_SCN_MEM_EXECUTE=entry == 0x1000),
        DIRECTORY_ENTRY_IMPORT=[
            SimpleNamespace(dll=dll.encode('ascii'), imports=[
                SimpleNamespace(name=item.encode('ascii') if isinstance(item, str) else None,
                                ordinal=item if isinstance(item, int) else None)
                for item in values])
            for dll, values in imports.items()
        ],
    )


class CeSdkAuditTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.exe = Path(scratch.name) / 'test.exe'
        self.exe.write_bytes(b'fixture')
        self.evidence = Path(scratch.name) / 'rom.json'
        modules = {}
        for dll, exports in {
            'coredll.dll': {1: 'FindFirstDevice', 2: 'FindClose', 3: 'OutputDebugStringW',
                            4: 'DeviceIoControl', 5: 'CreateWindowExW', 6: 'GetLastError'},
            'ddraw.dll': {1: 'DirectDrawCreate'},
        }.items():
            modules[dll] = {'exports': [{'ordinal': ordinal, 'name': name, 'rva': '0x100'}
                                        for ordinal, name in exports.items()]}
        self.evidence.write_text(json.dumps({'modules': modules}), encoding='utf-8')

    def test_resolves_mixed_name_and_ordinal_imports(self):
        pe = fake_pe({'coredll.dll': ['OutputDebugStringW', 5], 'ddraw.dll': [1]})
        with patch('build_ce_sdk_probes.pefile.PE', return_value=pe):
            result = audit(self.exe, 'ddraw', self.evidence)
        self.assertEqual(result['imports']['ddraw.dll'], ['DirectDrawCreate'])
        self.assertEqual(result['entry_rva'], '0x1001')

    def test_rejects_driver_access_and_armnt(self):
        imports = {'coredll.dll': [1, 2, 3, 4, 6]}
        with patch('build_ce_sdk_probes.pefile.PE', return_value=fake_pe(imports)):
            with self.assertRaisesRegex(ValueError, 'unexpected imports.*DeviceIoControl'):
                audit(self.exe, 'dsp', self.evidence)
        with patch('build_ce_sdk_probes.pefile.PE', return_value=fake_pe(imports, machine=0x1c4)):
            with self.assertRaisesRegex(ValueError, '0x01c2'):
                audit(self.exe, 'dsp', self.evidence)

    def test_rejects_unresolved_coredll_export(self):
        pe = fake_pe({'coredll.dll': [1, 2, 3, 99]})
        with patch('build_ce_sdk_probes.pefile.PE', return_value=pe):
            with self.assertRaisesRegex(ValueError, 'missing from GD13MY ROM'):
                audit(self.exe, 'dsp', self.evidence)


if __name__ == '__main__':
    unittest.main()
