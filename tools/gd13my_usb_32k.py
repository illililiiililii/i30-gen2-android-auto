"""Build a read-only, single-partition 32 KiB FAT32 USB for WinCE bench tests."""

from bisect import bisect_right
from hashlib import file_digest
from io import BufferedIOBase
import json
from mmap import ACCESS_READ, mmap
from os import fstat
from pathlib import PurePosixPath
from struct import pack_into, unpack_from

from pyfatfs.PyFatFS import PyFatBytesIOFS

from gd13my_shell_recovery_usb import usb_partition_offset
from stage_gd13my_media import host_files


SECTOR = 512
CLUSTER = 32 * 1024
RESERVED = 32
COPIES = 2


class BenchUsb(BufferedIOBase):
    """Expose FAT metadata in RAM and serve contiguous payloads from read-only files."""

    def __init__(self, carrier, metadata, extents=(), *, building=False):
        self.carrier = carrier
        self.size = fstat(carrier.fileno()).st_size
        self.metadata = metadata
        self.building = building
        self.extents = sorted(extents)
        self.starts = [entry[0] for entry in self.extents]
        self.position = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def writable(self):
        return self.building

    def fileno(self):
        return self.carrier.fileno()

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        if whence not in (0, 1, 2):
            raise ValueError('Unknown USB seek origin')
        position = (0, self.position, self.size)[whence] + offset
        if position < 0:
            raise ValueError("Negative USB seek")
        self.position = position
        return position

    def read(self, size=-1):
        start = self.position
        end = self.size if size < 0 else min(start + size, self.size)
        if end <= start:
            return b''
        self.position = end
        result = bytearray(end - start)
        stop = min(end, len(self.metadata))
        if start < stop:
            result[:stop - start] = self.metadata[start:stop]
        index = max(0, bisect_right(self.starts, start) - 1)
        while index < len(self.extents) and self.extents[index][0] < end:
            origin, payload = self.extents[index]
            first, last = max(start, origin), min(end, origin + len(payload))
            if first < last:
                result[first - start:last - start] = payload[first - origin:last - origin]
            index += 1
        return bytes(result)

    def write(self, data):
        start, end = self.position, self.position + len(data)
        if not self.building or end > len(self.metadata):
            raise OSError('USB writes are limited to the in-memory FAT and directories')
        self.metadata[start:end] = data
        self.position = end
        return len(data)


def empty_volume(source):
    offset = usb_partition_offset(source)
    source.seek(0)
    mbr = bytearray(source.read(SECTOR))
    if mbr[446] != 0 or mbr[450] != 0x0C or any(mbr[462:510]):
        raise ValueError('Expected a nonbootable single FAT32 LBA partition')
    sectors, = unpack_from('<I', mbr, 458)
    per_cluster = CLUSTER // SECTOR
    fat_sectors = ((sectors - RESERVED) + (per_cluster * 128 + COPIES) - 1) // (per_cluster * 128 + COPIES)
    clusters = (sectors - RESERVED - COPIES * fat_sectors) // per_cluster
    if offset + sectors * SECTOR > fstat(source.fileno()).st_size:
        raise ValueError('Carrier FAT32 partition extends past the device')
    if not 65525 <= clusters <= fat_sectors * 128 - 2:
        raise ValueError('Carrier is too small for FAT32 with 32 KiB clusters')
    data_offset = offset + (RESERVED + COPIES * fat_sectors) * SECTOR
    # Root and the OEM's small directory tree are allocated before the payloads.
    metadata = bytearray(data_offset + 32 * CLUSTER)
    mbr[:446] = bytes(446)
    metadata[:SECTOR] = mbr
    boot = bytearray(SECTOR)
    boot[:11] = b'\xeb\x58\x90MSWIN4.1'
    pack_into('<HBHBHHBHHHII', boot, 11, SECTOR, per_cluster, RESERVED, COPIES, 0, 0,
              0xf8, 0, 63, 255, offset // SECTOR, sectors)
    pack_into('<IHHIHH', boot, 36, fat_sectors, 0, 0, 2, 1, 6)
    boot[64:90] = b'\x80\x00\x29\x31\x32\x4b\x33GD13MY     FAT32   '
    boot[510:] = b'\x55\xaa'
    for location in (offset, offset + 6 * SECTOR):
        metadata[location:location + SECTOR] = boot
    for location in (offset + SECTOR, offset + 7 * SECTOR):
        pack_into('<I', metadata, location, 0x41615252)
        pack_into('<IIII', metadata, location + 484, 0x61417272, clusters - 1, 3, 0xaa550000)
    for copy in range(COPIES):
        pack_into('<III', metadata, offset + (RESERVED + copy * fat_sectors) * SECTOR,
                  0x0ffffff8, 0x0fffffff, 0x0fffffff)
    return metadata, offset, clusters


def staged_usb_32k(source, bundle, stack):
    tree = bundle / 'USB'
    manifest = json.loads((bundle / 'manifest.json').read_bytes())['files']
    files = host_files(tree)
    if files.keys() != manifest.keys():
        raise ValueError('USB stage paths differ from the manifest')
    metadata, offset, clusters = empty_volume(source)
    extents = []
    with PyFatBytesIOFS(BenchUsb(source, metadata, building=True), offset=offset, preserve_case=True) as fs:
        for path in files.values():
            name = PurePosixPath(path.relative_to(tree).as_posix())
            if name.parent != PurePosixPath('.'):
                fs.makedirs(str(name.parent), recreate=True)
            fs.create(str(name))
        for key,path in files.items():
            size = manifest[key]['bytes']
            if path.stat().st_size != size:
                raise ValueError(f'Unexpected staged file length: {key}')
            if not size:
                continue
            chain = fs.fs.allocate_bytes(size)
            if chain[-1] >= clusters + 2 or chain != list(range(chain[0], chain[0]+len(chain))):
                raise ValueError(f'USB staging requires a contiguous in-bounds chain: {key}')
            dentry = fs._get_dir_entry(path.relative_to(tree).as_posix())
            dentry.set_cluster(chain[0])
            dentry.filesize = size
            fs.fs.update_directory_entry(dentry.get_parent_dir())
            origin = offset + fs.fs.get_data_cluster_address(chain[0])
            handle = stack.enter_context(path.open('rb'))
            extents.append((origin, stack.enter_context(mmap(handle.fileno(), 0, access=ACCESS_READ))))
        fs.fs.flush_fat()
        allocated = {i for i in range(2, clusters + 2) if fs.fs.fat[i]}
    next_free = next(i for i in range(2, clusters + 2) if i not in allocated)
    for location in (offset + SECTOR, offset + 7 * SECTOR):
        pack_into('<II', metadata, location + 488, clusters - len(allocated), next_free)
    with PyFatBytesIOFS(BenchUsb(source, metadata, extents), offset=offset) as fs:
        if fs.fs.bytes_per_cluster != CLUSTER or fs.fs.fat_type != fs.fs.FAT_TYPE_FAT32:
            raise ValueError('The virtual USB did not mount as 32 KiB FAT32')
        names = {name.casefold().lstrip('/'): name for name in fs.walk.files('/')}
        if names.keys() != manifest.keys():
            raise ValueError('Virtual USB directories differ from the staged tree')
        for key,name in names.items():
            with fs.openbin(name, 'r') as data:
                if fs.getsize(name) != manifest[key]['bytes'] or file_digest(data, 'sha256').hexdigest() != manifest[key]['sha256']:
                    raise ValueError(f'Virtual USB readback failed: {name}')
    return BenchUsb(source, metadata, extents), {'files_verified': len(names), 'cluster_bytes': CLUSTER,
                                               'partition_start_lba': offset // SECTOR,
                                               'partition_count': 1, 'fat_copies': COPIES}
