from array import array
from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

if find_spec('PIL'):
    from retheme_gd13my_native_navy import (
        LIGHT, LIGHT_PALETTE, UNTOUCHED_WORDS, recolor, rgb565, warning_surround,
    )


@unittest.skipUnless(find_spec('PIL'), 'Pillow is required by the native resource builder')
class NativeNavyTests(unittest.TestCase):
    def test_shading_preserves_native_keys_and_bmp_padding(self):
        keys = tuple(sorted(UNTOUCHED_WORDS))
        fill = rgb565(*LIGHT[0][0])
        row = array('H', (*keys, fill, 0x1357))
        words = row * 3
        pitch = len(row)
        recolor(words, pitch - 1, 3, pitch, LIGHT_PALETTE)

        for y in range(3):
            start = y * pitch
            self.assertEqual(tuple(words[start:start + len(keys)]), keys)
            self.assertEqual(words[start + pitch - 1], 0x1357)
        self.assertNotEqual(words[len(keys)], words[2 * pitch + len(keys)])

    def test_warning_body_and_native_consent_band_remain_exact(self):
        panel = rgb565(8, 18, 32)
        foreground = rgb565(222, 227, 249)
        baseline = array('H', [panel]) * (800 * 480)
        baseline[(479 - 220) * 800 + 250] = foreground
        candidate = warning_surround(baseline, 800, 480, 800, boot=True)

        for y in range(65, 367):
            start = (479 - y) * 800
            self.assertEqual(candidate[start + 86:start + 724], baseline[start + 86:start + 724])
        self.assertEqual(candidate[:800 * (480 - 375)], baseline[:800 * (480 - 375)])
        self.assertNotEqual(candidate[(479 - 38) * 800 + 400], panel)
