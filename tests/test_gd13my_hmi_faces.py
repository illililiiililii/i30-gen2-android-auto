"""Regression checks for scale artwork and forced black menu captions on .061."""

from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
BASE = ROOT / 'build/native-capsules-release/app/GD13MY'

if find_spec('PIL') and find_spec('pefile'):
    from refine_gd13my_hmi_faces import ARCHIVE_NAMES, NAV, app_files, navigation


@unittest.skipUnless(find_spec('PIL') and find_spec('pefile') and (BASE / 'APP.hdr').is_file(),
                     'Requires the local capsules reference APP and resource tools')
class NavigationFaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        members = dict(app_files(*[(BASE / n).read_bytes() for n in ARCHIVE_NAMES]))
        cls.art = navigation(members[NAV])

    def test_scale_ruler_and_approved_clock_use_reference_art(self):
        for number in (1034, 1035, 1096):
            self.assertNotIn(number, self.art)

    def test_native_black_caption_has_a_light_pressed_face(self):
        # The label is composited later. Sample its actual lane on the settings tile.
        for y in (29, 42, 55):
            with self.subTest(y=y):
                self.assertGreater(min(self.art[210].getpixel((158, y))), 160)
                self.assertLess(max(self.art[209].getpixel((158, y))), 140)
