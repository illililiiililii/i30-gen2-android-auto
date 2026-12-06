from pathlib import Path
from struct import pack_into, unpack_from
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_menu_art import MENU_RECT, TRANSPARENT, paint_menu_button
from patch_gd13my_settings import FONT, TITLE, menu_button


class MenuArtTests(unittest.TestCase):
    def test_transparency_and_selection_resources(self):
        x, _, width, height = MENU_RECT
        self.assertEqual(x + width // 2, 400)
        state_images = [paint_menu_button(state, TITLE, FONT) for state in (0, 1, 3)]
        stride = (width * 2 + 3) & ~3
        for pixels in state_images:
            self.assertEqual(len(pixels), stride * height)
            for left in (0, width - 1):
                self.assertEqual(unpack_from('<H', pixels, left * 2)[0], TRANSPARENT)
                self.assertEqual(unpack_from('<H', pixels, stride * (height - 1) + left * 2)[0], TRANSPARENT)
            self.assertNotEqual(unpack_from('<H', pixels, stride * (height // 2) + width)[0], TRANSPARENT)
        self.assertEqual(len(set(map(bytes, state_images))), 3)

    def test_resized_resource_preserves_the_pixel_offset_and_transparency(self):
        old = bytearray(81 + 260 * 53)
        old[:3], old[11:13] = b'RC\x01', b'BM'
        pack_into('<I', old, 21, 70)
        pack_into('<iiHHI', old, 29, 129, 53, 1, 16, 3)
        pack_into('<III', old, 65, 0xf800, 0x07e0, 0x001f)
        old[77:81] = b'\x12\x34\x56\x78'
        resized = menu_button(old, 0)
        self.assertEqual(unpack_from('<I', resized, 3), (len(resized) - 7,))
        self.assertEqual(unpack_from('<I', resized, 13), (len(resized) - 11,))
        self.assertEqual(unpack_from('<ii', resized, 29), MENU_RECT[2:])
        self.assertEqual(resized[77:81], old[77:81])
        self.assertEqual(unpack_from('<H', resized, 81), (TRANSPARENT,))
