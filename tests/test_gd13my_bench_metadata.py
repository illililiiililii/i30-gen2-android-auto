from hashlib import md5
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_gd13my_bench_metadata import verify_inventory


class BenchMetadataTests(unittest.TestCase):
    def test_outer_and_inner_crc_with_empty_and_overlaid_files(self):
        with TemporaryDirectory() as temp:
            source = Path(temp) / 'source'
            model = source / 'GD13MY'
            candidate = Path(temp) / 'candidate'
            model.mkdir(parents=True)
            candidate.mkdir()
            (model / 'APP.hdr').write_bytes(b'stock')
            (candidate / 'APP.hdr').write_bytes(b'candidate')
            (model / 'ACC.spd.000').write_bytes(b'')
            (source / 'install.exe').write_bytes(b'installer')
            digest = md5(b'installer').digest()
            (source / 'install.md5').write_bytes(digest)
            body = b'APP.hdr\t9\t%08x\r\nACC.spd.000\t0\t\r\n' % crc32(b'candidate')
            manifest = b'%08x\r\n' % crc32(body) + body
            version = [b'+|fixture']
            for name, data in [(b'APP.hdr', b'candidate'), (b'ACC.spd.000', b''), (b'install.crc', manifest)]:
                unsigned = crc32(data)
                signed = unsigned - 2**32 if unsigned >= 2**31 else unsigned
                version.append(b'i30_2013\\GD13MY|%s|1|%d|%d|1' % (name, signed, len(data)))
            metadata = {'install.crc': manifest, 'i30_2013.ver': b'\n'.join(version)}
            verify_inventory(source, candidate, metadata)
            (source / 'install.md5').write_bytes(bytes(16))
            with self.assertRaisesRegex(ValueError, 'Installer MD5'):
                verify_inventory(source, candidate, metadata)
            (source / 'install.md5').write_bytes(digest)
            (candidate / 'APP.hdr').write_bytes(b'Candidate')
            with self.assertRaisesRegex(ValueError, 'Version inventory'):
                verify_inventory(source, candidate, metadata)
