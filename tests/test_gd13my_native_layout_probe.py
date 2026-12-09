"""Check the native layout experiment against the local sealed APP."""
from pathlib import Path
from struct import unpack_from
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from probe_gd13my_native_layout import (
    ARCHIVE_NAMES, MAIN_CONTROLS, MAIN_SHOT, NAV, SLOTS, SIZE, app_files, index_layout,
    menu, relocated_system_page,
)
from retheme_gd13my_gcf import AA_CONTROL

BASE = ROOT / 'build/native-faces-lcd/app/GD13MY'


@unittest.skipUnless((BASE / 'APP.hdr').exists(), 'Requires the local 0e72c4f APP')
class NativeLayoutProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = dict(app_files(*[(BASE / name).read_bytes() for name in ARCHIVE_NAMES]))
        cls.original = files[NAV]
        cls.layout = menu(cls.original)

    def test_menu_hits_match_new_art_and_keep_native_ids(self):
        a = index_layout(self.original)[3]
        b = index_layout(self.layout)[3]
        self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], [MAIN_SHOT])
        for offset, (reference, _) in MAIN_CONTROLS.items():
            event = reference[-1]
            x, y, w, h, actual = unpack_from('<5H', b[MAIN_SHOT], offset + 12)
            self.assertEqual(actual, event)
            if offset == AA_CONTROL:
                self.assertEqual(a[MAIN_SHOT][offset:offset+22], b[MAIN_SHOT][offset:offset+22])
            else:
                self.assertEqual((x,y,w,h), SLOTS[event] + SIZE)
                self.assertLessEqual(y+h, 369)

    def test_new_record_preserves_old_records_and_guid_uniqueness(self):
        candidate = relocated_system_page(self.layout)
        old_index, _, old_base, old = index_layout(self.layout)
        index, _, base, new = index_layout(candidate)
        self.assertEqual(new[:-1], old)
        self.assertEqual(self.layout[old_base:], candidate[base:])
        self.assertEqual(self.layout[old_index:old_index+2203*20], candidate[index:index+2203*20])
        ids = [candidate[i:i+16] for i in range(44,index,20)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[-1], self.layout[44+20*46:60+20*46])
        self.assertEqual(unpack_from('<5H',new[-1],0xc5b),(251,263,298,108,3))
        self.assertEqual(unpack_from('<5H',new[46],0xc5b),(455,216,298,108,3))
