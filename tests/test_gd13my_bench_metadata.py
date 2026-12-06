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
            (source / 'i30_2013.ver').write_bytes(metadata['i30_2013.ver'])
            (model / 'install.crc').write_bytes(manifest)
            verify_inventory(source, candidate, metadata)
            for changed in (version[:-1], version + [version[1]]):
                with self.assertRaisesRegex(ValueError, 'Version inventory entries'):
                    verify_inventory(source, candidate, dict(metadata, **{'i30_2013.ver': b'\n'.join(changed)}))
            reduced_body = body.split(b'\r\n', 1)[0] + b'\r\n'
            reduced_manifest = b'%08x\r\n' % crc32(reduced_body) + reduced_body
            reduced_row = version[-1].split(b'|')
            reduced_crc = crc32(reduced_manifest)
            if reduced_crc >= 2**31:
                reduced_crc -= 2**32
            reduced_row[3:5] = str(reduced_crc).encode(), str(len(reduced_manifest)).encode()
            reduced_version = b'\n'.join([*version[:-1], b'|'.join(reduced_row)])
            with self.assertRaisesRegex(ValueError, 'Model inventory entries'):
                verify_inventory(source, candidate, {'install.crc': reduced_manifest, 'i30_2013.ver': reduced_version})
            (source / 'install.md5').write_bytes(bytes(16))
            with self.assertRaisesRegex(ValueError, 'Installer MD5'):
                verify_inventory(source, candidate, metadata)
            (source / 'install.md5').write_bytes(digest)
            (candidate / 'APP.hdr').write_bytes(b'Candidate')
            with self.assertRaisesRegex(ValueError, 'Version inventory'):
                verify_inventory(source, candidate, metadata)
