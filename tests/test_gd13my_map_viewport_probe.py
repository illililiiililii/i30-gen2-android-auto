"""Constrain each viewport experiment to its documented stock dimension instruction."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from probe_gd13my_map_viewport import ARCHIVE_NAMES, NAVI_EXE, app_files, viewport_probe
import pefile

BASE = ROOT / 'build/native-faces-lcd/app/GD13MY'


@unittest.skipUnless((BASE / 'APP.hdr').exists(), 'Requires the local 0e72c4f APP')
class ViewportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dict(app_files(*[(BASE / n).read_bytes() for n in ARCHIVE_NAMES]))[NAVI_EXE]
        cls.pe = pefile.PE(data=cls.data)

    def test_fixed_and_live_map_probes_are_independent(self):
        for live, addresses, instruction in (
                (False, (0x145198, 0x168750), bytes.fromhex('022ca0e3')),
                (True, (0x17ddfc,), bytes.fromhex('197ea0e3'))):
            with self.subTest(live=live):
                expected = bytearray(self.data)
                for addr in addresses:
                    start = self.pe.get_offset_from_rva(addr - self.pe.OPTIONAL_HEADER.ImageBase)
                    expected[start:start+4] = instruction
                self.assertEqual(viewport_probe(self.data, live_map=live), bytes(expected))
