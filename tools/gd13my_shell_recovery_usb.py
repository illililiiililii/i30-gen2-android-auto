"""Add an explicitly launched registry probe to read-only OEM USB media in RAM."""

from hashlib import file_digest
from io import BufferedIOBase
from os import fstat
from struct import unpack_from

from pyfatfs.PyFatFS import PyFatBytesIOFS

from build_gd13my_app_archive import ARCHIVE_HASHES, ARCHIVE_NAMES
from verify_gd13my_accel import ROOT, build, rom_exports


STOCK_FILES = {
    '/avnrecovery.exe': '3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770',
    '/install.exe': 'cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a',
    '/install.md5': '48af6031fe2eba6b3df4c9d58bbbab305244eff57b722788f98df1ecfef4108e',
    **{f'/gd13my/{name.casefold()}': digest for name, digest in zip(ARCHIVE_NAMES, ARCHIVE_HASHES, strict=True)},
}
PROBE_NAME = '/TFAT16.EXE'
BLOCK_SIZE = 65536


class UsbFixture(BufferedIOBase):
    """Copy modified blocks into memory, while all reads share the source cursor."""

    def __init__(self, source):
        self.source = source
        self.blocks = {}
        self.allow_write = False
        self.size = fstat(source.fileno()).st_size

    def readable(self):
        return True

    def seekable(self):
        return True

    def writable(self):
        return self.allow_write

    def fileno(self):
        return self.source.fileno()

    def tell(self):
        return self.source.tell()

    def seek(self, offset, whence=0):
        return self.source.seek(offset, whence)

    def read(self, count=-1):
        start = self.tell()
        original = self.source.read(count)
        end = start + len(original)
        if not original or not self.blocks:
            return original
        changed = None
        for index in range(start // BLOCK_SIZE, (end - 1) // BLOCK_SIZE + 1):
            block = self.blocks.get(index)
            if block is None:
                continue
            origin = index * BLOCK_SIZE
            first, last = max(start, origin), min(end, origin + BLOCK_SIZE)
            if changed is None:
                changed = bytearray(original)
            changed[first - start:last - start] = block[first - origin:last - origin]
        return bytes(changed) if changed is not None else original

    def write(self, payload):
        if not self.allow_write:
            raise OSError('The USB fixture is read-only')
        start = self.tell()
        end = start + len(payload)
        if not 0 <= start <= end <= self.size:
            raise OSError('USB fixture write outside the source image')
        for index in range(start // BLOCK_SIZE, (end + BLOCK_SIZE - 1) // BLOCK_SIZE):
            origin = index * BLOCK_SIZE
            if index not in self.blocks:
                self.source.seek(origin)
                self.blocks[index] = bytearray(self.source.read(BLOCK_SIZE))
            first, last = max(start, origin), min(end, origin + BLOCK_SIZE)
            self.blocks[index][first - origin:last - origin] = payload[first - start:last - start]
        self.source.seek(end)
        return len(payload)


def inventory(fs):
    files = {}
    for path in fs.walk.files('/'):
        key = path.casefold()
        if key in files:
            raise ValueError('Duplicate name in the USB fixture')
        with fs.openbin(path, 'r') as stream:
            files[key] = file_digest(stream, 'sha256').hexdigest()
    return files


def usb_partition_offset(source):
    source.seek(0)
    mbr = source.read(512)
    if len(mbr) != 512 or mbr[510:] != b'\x55\xaa':
        raise ValueError('Expected the partitioned OEM rescue USB image')
    start, count = unpack_from('<II', mbr, 454)
    if not (0 < start < start + count <= fstat(source.fileno()).st_size // 512):
        raise ValueError('Expected the partitioned OEM rescue USB image')
    return start * 512


def shell_probe_usb(source, compiler, work):
    offset = usb_partition_offset(source)
    fixture = UsbFixture(source)
    with PyFatBytesIOFS(UsbFixture(source), offset=offset) as fs:
        original = inventory(fs)
    mismatched = [path for path, digest in STOCK_FILES.items() if original.get(path) != digest]
    if mismatched:
        raise ValueError('Missing or changed GD13MY OEM recovery payload: ' + ', '.join(mismatched))
    if PROBE_NAME.casefold() in original:
        raise ValueError('The recovery media already has a TFAT16 probe')
    api = ('RegOpenKeyExW', 'RegQueryValueExW', 'RegSetValueExW', 'RegCloseKey',
           'OutputDebugStringW', 'ExitThread', 'MessageBoxW')
    probe, _ = build(compiler, work, work, rom_exports(), 'tfat16-profile', api,
                     (ROOT / 'src/ce/experiments/ce_tfat16_profile_probe.c',))
    fixture.allow_write = True
    with PyFatBytesIOFS(fixture, offset=offset, preserve_case=True) as fs:
        fs.writebytes(PROBE_NAME, probe.read_bytes())
        # Keep the overlay open for the USB controller after PyFatFS closes it.
        blocks = fixture.blocks
    mounted = UsbFixture(source)
    mounted.blocks = blocks
    with PyFatBytesIOFS(mounted, offset=offset) as fs:
        after = inventory(fs)
    with probe.open('rb') as executable:
        digest = file_digest(executable, 'sha256').hexdigest()
    if after.pop(PROBE_NAME.casefold(), None) != digest or original != after:
        raise ValueError('The USB fixture changed an OEM payload')
    result = UsbFixture(source)
    result.blocks = blocks
    return result, {'stock_payloads_verified': len(original), 'additional_file': PROBE_NAME,
                    'sha256': digest, 'volatile_blocks': len(blocks)}
