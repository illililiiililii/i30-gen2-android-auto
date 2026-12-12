"""Check the virtual receiver's microphone data gate without recording audio."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from verify_gd13my_virtual_phone import GearheadStartupPhone, microphone_passed


class MicDelivery(unittest.TestCase):
    def setUp(self):
        self.phone = GearheadStartupPhone.__new__(GearheadStartupPhone)
        self.phone.__dict__.update(av_mode='mic-pcm', mic_status=None, mic_closed=False,
                                   mic_bytes=0, mic_blocks=0, mic_nonzero=False, mic_timestamp=-1,
                                   mic_session=None)
        self.sent = []
        self.phone.send = lambda code, data, channel: self.sent.append((code, data, channel))

    def feed(self, code, data):
        self.phone.handle(SimpleNamespace(channel=self.phone.MIC, code=code, payload=data))

    def test_open_close_without_data_is_insufficient(self):
        self.feed(0x8006, bytes((8, 0, 16, 1)))
        self.feed(0x8006, bytes((8, 0)))
        self.assertFalse(microphone_passed(self.phone))

    def test_three_acks_before_close(self):
        self.feed(0x8006, bytes((8, 0, 16, 13)))
        self.assertEqual(self.sent, [])
        for stamp in (1, 2, 3):
            self.feed(0, stamp.to_bytes(8, 'big') + bytes((1, 0)))
        self.assertEqual(self.sent[:3], [(0x8004, bytes((8, 13, 16, 1)), self.phone.MIC)] * 3)
        self.assertEqual(self.sent[3], (0x8005, bytes((8, 0)), self.phone.MIC))
        self.assertFalse(microphone_passed(self.phone))
        self.feed(0x8006, bytes((8, 0)))
        self.assertTrue(microphone_passed(self.phone))
        self.assertTrue(self.phone.mic_nonzero)

    def test_truncated_pcm_rejected(self):
        self.feed(0x8006, bytes((8, 0, 16, 1)))
        for length in (8, 9):
            with self.assertRaises(ValueError):
                self.feed(0, bytes(length))

    def test_non_monotonic_pcm_rejected(self):
        self.feed(0x8006, bytes((8, 0, 16, 1)))
        self.feed(0, bytes(10))
        with self.assertRaises(ValueError):
            self.feed(0, bytes(10))
