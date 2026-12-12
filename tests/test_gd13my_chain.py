"""Regression checks for loss of writes during compression of a restore history."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from verify_gd13my_rc28_chain import check_delta


class RestoreDelta(unittest.TestCase):
    def test_preserve_predecessor_and_every_changed_or_new_block(self):
        old = {10: b'a', 11: b'b', 12: b'c'}
        writes = {10: b'a', 11: b'x', 13: b'd'}
        check_delta(old, writes, {11: b'x', 13: b'd'})
        for invalid in ({11: b'x'}, {13: b'd'}, {11: b'b', 13: b'd'},
                        {11: b'x', 13: b'd', 12: b'c'}):
            with self.subTest(delta=invalid), self.assertRaises(ValueError):
                check_delta(old, writes, invalid)
        self.assertEqual(old, {10: b'a', 11: b'b', 12: b'c'})
