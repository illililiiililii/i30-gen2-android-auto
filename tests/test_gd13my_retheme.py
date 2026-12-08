from pathlib import Path
from itertools import combinations
from struct import unpack_from
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_gd13my_app_archive import ARCHIVE_NAMES
from build_gd13my_diska import app_files
from retheme_gd13my_gcf import (
    AA_HEIGHT, AA_MENU_STATES, AA_WIDTH, AV, NAV, MAIN_CONTROLS, MAIN_SHOT, bitmap_layout,
    index_layout, palette, theme_gcf,
)


class ThemeTests(unittest.TestCase):
    def test_distinct_menu_controls_do_not_overlap(self):
        rectangles = {new for _, new in MAIN_CONTROLS.values()}
        for x, y, w, h in rectangles:
            self.assertGreaterEqual(min(w, h), 44)
            self.assertGreaterEqual(min(x, y), 0)
            self.assertLessEqual(x + w, 800)
            self.assertLessEqual(y + h, 480)
        for (x, y, w, h), (u, v, a, b) in combinations(rectangles, 2):
            # The two alternate route controls share one rectangle and only
            # appear one at a time in the OEM shot.
            self.assertTrue(x + w <= u or u + a <= x or y + h <= v or v + b <= y)

    def test_palette_preserves_compositor_keys_and_warnings(self):
        for word in (0x0000, 0xf818, 0xf81f, 0xf800, 0xffe0, 0xffff):
            self.assertEqual(palette(word), word)
        self.assertNotEqual(palette(0x2110), 0x2110)

    @unittest.skipUnless(Path('build/gd13my-product-final-hold/USB/GD13MY/APP.hdr').is_file(),
                         'sealed local .061 package is required')
    def test_sealed_resources_keep_camera_assets_and_menu_event_ids(self):
        package = Path('build/gd13my-product-final-hold/USB/GD13MY')
        members = dict(app_files(*((package / name).read_bytes() for name in ARCHIVE_NAMES)))
        navy, _ = theme_gcf(members[NAV], NAV)
        original_shot = index_layout(members[NAV])[3][MAIN_SHOT]
        themed_shot = index_layout(navy)[3][MAIN_SHOT]
        for offset, (old, new) in MAIN_CONTROLS.items():
            self.assertEqual(unpack_from('<5H', original_shot, offset + 12), old)
            self.assertEqual(unpack_from('<5H', themed_shot, offset + 12), new + old[4:])
        old = members[AV]
        new, report = theme_gcf(old, AV)
        index, _, base, _ = index_layout(old)
        self.assertEqual(old[:base], new[:base])
        for number in report['preserved_camera_resources']:
            entry = base + unpack_from('<I', old, index + number * 20 + 16)[0]
            end = entry + 7 + unpack_from('<I', old, entry + 3)[0]
            self.assertEqual(old[entry:end], new[entry:end])
        self.assertEqual(len(old), len(new))
        index, _, base, _ = index_layout(navy)
        self.assertEqual(len(navy) - len(members[NAV]), 3 * (AA_WIDTH * AA_HEIGHT - 210 * 53) * 2)
        for number in AA_MENU_STATES:
            entry = base + unpack_from('<I', navy, index + number * 20 + 16)[0]
            self.assertEqual(bitmap_layout(navy, entry)[2:4], (AA_WIDTH, AA_HEIGHT))
        entry = base + unpack_from('<I', navy, index + 1412 * 20 + 16)[0]
        offset, _, _, height, stride = bitmap_layout(navy, entry)
        for y in range(35, 386):
            start = offset + ((height - y - 1) * stride + 55) * 2
            end = start + (744 - 55 + 1) * 2
            self.assertEqual(members[NAV][start:end], navy[start:end])
