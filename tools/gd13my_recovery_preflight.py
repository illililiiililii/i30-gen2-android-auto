"""Verify a locked, local GD13MY .061 recovery image before a PC bench boot."""

from contextlib import contextmanager
from hashlib import md5, sha256
import json
import os
from pathlib import Path
from posixpath import normpath
from stat import S_ISREG
import sys
from zlib import crc32

from pyfatfs.PyFatFS import PyFatBytesIOFS

from build_gd13my_app_archive import stock_members
from gd13my_shell_recovery_usb import usb_partition_offset


MODEL = 'GD13MY.KOR.SOP.00.061'
ROM_SHA256 = '272b17f49f8c3dd9854755b25a7e6f0173bffb9b53798126c1ecb3f025f7c91e'
MANIFEST_SHA256 = 'a20699142efc22b8765c793bcd1ed49ee49bccbfa5ea7e5824705e0319fa7fcc'
RESCUE_SHA256 = 'd23bfd6ff3976f6f53b0d834764beef3ea54919520899374866d5d3f0a79e60c'
CRC_BLOCK = 32 * 1024 * 1024


class CheckedImage:
    """Bind each guest read to the bytes in the trusted whole-image digest."""
    BLOCK = 65536

    def __init__(self, stream):
        self.stream = stream
        self.size = os.fstat(stream.fileno()).st_size
        self.hashes = []
        self.position = 0
        stream.seek(0)
        digest = sha256()
        for start in range(0, self.size, self.BLOCK):
            data = stream.read(min(self.BLOCK, self.size - start))
            if len(data) != min(self.BLOCK, self.size - start):
                raise OSError('Short recovery image read')
            digest.update(data)
            self.hashes.append(sha256(data).digest())
        if digest.hexdigest() != RESCUE_SHA256:
            raise ValueError('Unverified full recovery image SHA-256')

    def fileno(self):
        return self.stream.fileno()

    def seek(self, offset):
        if not 0 <= offset <= self.size:
            raise ValueError('Recovery image offset out of range')
        self.position = offset
        return offset

    def read(self, size):
        if not 0 <= size <= self.size - self.position:
            raise OSError('Recovery read outside verified image')
        start = self.position
        end = start + size
        result = bytearray()
        while start < end:
            block, skip = divmod(start, self.BLOCK)
            base = block * self.BLOCK
            self.stream.seek(base)
            data = self.stream.read(min(self.BLOCK, self.size - base))
            if sha256(data).digest() != self.hashes[block]:
                raise OSError('Recovery image changed or unreadable after verification')
            piece = data[skip:skip + end - start]
            result.extend(piece)
            start += len(piece)
        self.position = end
        return bytes(result)


@contextmanager
def locked_image(path):
    """Keep one Windows read handle and deny other handles write/delete access."""
    if sys.platform != 'win32':
        raise ValueError('Recovery preflight requires Windows file sharing enforcement')
    import ctypes
    from ctypes import wintypes
    import msvcrt

    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('Recovery media must be a local image file')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL.
    handle = create(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, 'rb', buffering=0) as stream:
        if not S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular recovery image file')
        yield stream


def verify_contents(fs, expected):
    paths = {}
    for path in fs.walk.files('/'):
        key = path.lstrip('/').casefold()
        if key in paths:
            raise ValueError(f'Duplicate recovery media file: {path}')
        paths[key] = path
    if paths.keys() != expected.keys():
        raise ValueError('Recovery file inventory mismatch: ' + ', '.join(sorted(paths.keys() ^ expected.keys())))

    values = {}
    for key, path in paths.items():
        length = checksum = 0
        digest = sha256()
        blocks = []
        if fs.getsize(path) != expected[key]['bytes']:
            raise ValueError(f'Recovery file size mismatch: {path}')
        with fs.openbin(path, 'r') as stream:
            while data := stream.read(CRC_BLOCK):
                digest.update(data)
                length += len(data)
                checksum = crc32(data, checksum)
                blocks.append(crc32(data))
        if {'bytes': length, 'sha256': digest.hexdigest()} != expected[key]:
            raise ValueError(f'Recovery file SHA-256 mismatch: {path}')
        values[key] = length, checksum, blocks

    version = fs.readbytes('/i30_2013.ver').decode('ascii').splitlines()
    if version[0].split('|')[2] != MODEL or fs.readbytes('/model.bin').splitlines()[0] != MODEL.encode('ascii'):
        raise ValueError('Recovery media model or firmware mismatch')
    for line in version[1:]:
        location, name, _, crc, size, _ = line.split('|')
        key = '/'.join((*location.casefold().split('\\')[1:], name.casefold()))
        if values[key][:2] != (int(size), int(crc) % 2**32):
            raise ValueError(f'OEM version inventory mismatch: {key}')
    for prefix in ('', '/GD13MY'):
        crc, body = fs.readbytes(prefix + '/install.crc').split(b'\n', 1)
        if crc32(body) != int(crc, 16):
            raise ValueError(f'Invalid OEM manifest CRC: {prefix or "/"}')
        for line in body.decode('ascii').splitlines():
            name, size, *checksums = line.split('\t')
            key = normpath(prefix + '/' + name.replace('\\', '/')).lstrip('/').casefold()
            length, _, blocks = values[key]
            if (length, blocks) != (int(size), [int(value, 16) for value in checksums if value]):
                raise ValueError(f'OEM file CRC mismatch: {key}')
    if md5(fs.readbytes('/install.exe')).digest() != fs.readbytes('/install.md5'):
        raise ValueError('OEM installer MD5 mismatch')
    members = stock_members(fs.readbytes('/APP.hdr'), fs.readbytes('/APP.spd.000'))
    if len(members) != 119:
        raise ValueError('Expected 119 official APP members')
    return {'model': MODEL, 'files_verified': len(values), 'stock_app_members': len(members)}


def verify_recovery_image(stream, manifest, rom):
    if sha256(rom.read_bytes()).hexdigest() != ROM_SHA256:
        raise ValueError('Unverified GD13MY .061 ROM for recovery bench')
    data = manifest.read_bytes()
    if sha256(data).hexdigest() != MANIFEST_SHA256:
        raise ValueError('Untrusted recovery manifest')
    expected = json.loads(data)['files']
    del expected['tfat16.exe']  # The separately launched service probe is absent from this fixture.
    checked = CheckedImage(stream)
    offset = usb_partition_offset(checked)
    with os.fdopen(os.dup(stream.fileno()), 'rb', buffering=0) as reader:
        with PyFatBytesIOFS(reader, offset=offset, preserve_case=True) as fs:
            result = verify_contents(fs, expected)
    checked.seek(0)
    result['image_sha256'] = RESCUE_SHA256
    return result, checked
