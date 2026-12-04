import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_gd13my_app_archive import validate_output_scope


class AppArchiveScopeTests(unittest.TestCase):
    def test_output_must_be_below_build_directory(self):
        self.assertEqual(validate_output_scope(Path('build/scope-test')).name, 'scope-test')
        for unsafe in (Path('firmware/original/GD13MY'), Path('build')):
            with self.subTest(path=str(unsafe)), self.assertRaises(ValueError):
                validate_output_scope(unsafe)


if __name__ == '__main__':
    unittest.main()
