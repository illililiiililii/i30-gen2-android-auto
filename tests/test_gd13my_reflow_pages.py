"""Native resource compatibility checks for the two picker controllers and viewport probe."""
from pathlib import Path
from struct import unpack_from
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / 'tools'))
from probe_gd13my_native_layout import ARCHIVE_NAMES, NAV, app_files, index_layout
from probe_gd13my_map_viewport import NAVI_EXE, viewport_probe
from reflow_gd13my_native_pages import (
    BOOKMARK_CONTROLS, DESTINATION, HEIGHT, POSITIONS, WIDTH, quick_panel, reflow_pickers,
)
from reflow_gd13my_settings import destination_rail
from retheme_gd13my_native_layout import source_bitmap
from retheme_gd13my_remaining_ui import transparent
import pefile

BASE = ROOT / 'build/native-faces-lcd/app/GD13MY'
SETTINGS_BASE = ROOT / 'build/native-home-qualification-v4/app/GD13MY'


@unittest.skipUnless((BASE/'APP.hdr').exists(),'Requires local 0e72c4f APP')
class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = dict(app_files(*[(BASE/n).read_bytes() for n in ARCHIVE_NAMES]))
        cls.old = cls.files[NAV]
        cls.pickers = reflow_pickers(cls.old)

    def test_shared_picker_resources_and_events(self):
        src = index_layout(self.old)[3]
        dst = index_layout(self.pickers)[3]
        self.assertEqual([i for i,shot in enumerate(src) if shot != dst[i]], [9,29])
        for i,(offset,_,_,ids,_) in enumerate(DESTINATION):
            for shot,pos in ((9,offset),(29,BOOKMARK_CONTROLS[i])):
                self.assertEqual(unpack_from('<4H',dst[shot],pos+12),(*POSITIONS[i],WIDTH,HEIGHT))
                self.assertEqual(src[shot][pos+20:pos+24],dst[shot][pos+20:pos+24])
            for n in ids:
                self.assertEqual(source_bitmap(self.pickers,n).size,(WIDTH,HEIGHT))

    def test_rail_retains_map_and_volume_resources(self):
        rail = quick_panel(self.pickers)
        src = index_layout(self.pickers)[3]
        dst = index_layout(rail)[3]
        self.assertEqual([i for i,shot in enumerate(src) if shot != dst[i]], [75])
        self.assertEqual(unpack_from('<4H',dst[75],20),(6,112,322,195))
        self.assertEqual(unpack_from('<5H',dst[75],0x4a2+12),(170,244,150,55,17))
        for n in (1034,1035,1096,1380):
            self.assertEqual(source_bitmap(self.pickers,n).tobytes(),source_bitmap(rail,n).tobytes())
        for n in (1920,):
            old,new = (source_bitmap(d,n) for d in (self.pickers,rail))
            self.assertEqual(new.getpixel((0,0)),transparent(old))

    def test_viewport_experiment_changes_only_guarded_dimension_words(self):
        old = self.files[NAVI_EXE]
        new = viewport_probe(old)
        p = pefile.PE(data=old)
        permitted = set()
        for address in (0x145198,0x168750):
            off = p.get_offset_from_rva(address-p.OPTIONAL_HEADER.ImageBase)
            self.assertEqual(unpack_from('<I',new,off)[0],0xe3a02c02)
            permitted.update(range(off,off+4))
        self.assertEqual(len(old),len(new))
        self.assertTrue(all(a==b or i in permitted for i,(a,b) in enumerate(zip(old,new))))


@unittest.skipUnless((SETTINGS_BASE/'APP.hdr').exists(),'Requires the sealed Home qualification APP')
class SavedPlaceTests(unittest.TestCase):
    def test_saved_place_positions_and_runtime_empty_icons(self):
        original = dict(app_files(*[(SETTINGS_BASE/n).read_bytes() for n in ARCHIVE_NAMES]))[NAV]
        updated = destination_rail(original)
        before,after = (index_layout(data)[3] for data in (original,updated))
        self.assertEqual([i for i,(old,new) in enumerate(zip(before,after,strict=True)) if old!=new],[9,29])
        for page, offsets in (
                (9,(0x1dc5,0x2297,0x25cb,0x2700,0x2835,0x296a)),
                (29,(0x2495,0x254e,0x2607,0x273e,0x2875,0x29ac))):
            for i,offset in enumerate(offsets):
                self.assertEqual(unpack_from('<4H',after[page],offset),(15+i*130,409,120,61))
                self.assertEqual(after[page][offset+8:offset+12],before[page][offset+8:offset+12])
        for number in (2138,2139,2140):
            old,new = (source_bitmap(data,number) for data in (original,updated))
            self.assertEqual(new.getpixel((0,0)),old.getpixel((0,0)))
            self.assertEqual(new.size,old.size)
            self.assertNotEqual(new.tobytes(),old.tobytes())
