from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from verify_dsp_h264_vectors import compare, pack_uyvy


class DspVectorTests(unittest.TestCase):
    def test_packed_uyvy_uses_interleaved_chroma_on_both_rows(self):
        i420 = bytes(range(8)) + b'\x10\x11\x20\x21'
        self.assertEqual(pack_uyvy(i420, 4, 2),
                         b'\x10\x00\x20\x01\x11\x02\x21\x03\x10\x04\x20\x05\x11\x06\x21\x07')

    def test_i420_oracle_rejects_wrong_order_layout_and_reference(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            frame_bytes = 320 * 240 * 3 // 2
            first, second = b'\x10' * frame_bytes, b'\x80' * frame_bytes
            reference = folder / 'reference.i420'
            reference.write_bytes(first + second)
            (folder / 'vector.json').write_text(json.dumps({
                'width': 320, 'height': 240, 'frames': 2,
                'reference_i420_sha256': sha256(first + second).hexdigest(),
            }), encoding='utf-8')
            self.assertEqual(compare(folder, reference, 'i420', None)['matching_frames'], 2)
            capture = folder / 'capture.i420'
            capture.write_bytes(second + first)
            self.assertEqual(compare(folder, capture, 'i420', None)['mismatching_display_indices'], [0, 1])
            with self.assertRaisesRegex(ValueError, 'capture byte count'):
                compare(folder, capture, 'uyvy', 672)
            reference.write_bytes(second + first)
            with self.assertRaisesRegex(ValueError, 'reference I420 checksum'):
                compare(folder, capture, 'i420', None)


if __name__ == '__main__':
    unittest.main()
