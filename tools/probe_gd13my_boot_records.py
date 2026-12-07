"""Compare existing DiskA boot records against the GD13MY ROM's FAT code."""

import argparse
from hashlib import sha256
import json
from os import fstat
from pathlib import Path
from struct import pack, unpack_from

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SB, UC_ARM_REG_SL, UC_ARM_REG_SP)

from audit_gd13my_recovery_clusters import read_sectors
from emulate_gd13my import ROM_PATH
from inspect_ce import inspect_rom, module_headers
from probe_gd13my_tfat_layout import formatter_text


def root_directory(stream, data_lba, cluster_sectors, fat_lba, max_cluster, cluster):
    """Read the reachable FAT32 root and its directory short names."""
    root_clusters, directories = [], []
    seen = set()
    while cluster < 0x0ffffff8:
        if not 2 <= cluster <= max_cluster or cluster in seen:
            raise ValueError(f'Invalid FAT32 root chain at cluster {cluster}')
        seen.add(cluster)
        first = data_lba + (cluster - 2) * cluster_sectors
        root_clusters.append({'cluster': cluster, 'first_lba': first})
        entries = read_sectors(stream, first, cluster_sectors)
        for offset in range(0, len(entries), 32):
            entry = entries[offset:offset + 32]
            if entry[0] == 0:
                return {'clusters': root_clusters, 'short_directories': directories,
                        'end_marker_lba': first + offset // 512}
            if entry[0] != 0xe5 and entry[11] & 0xd8 == 0x10:
                short_name = entry[:11].decode('ascii', errors='replace').rstrip()
                directories.append(short_name)
        sector, offset = divmod(cluster * 4, 512)
        cluster = unpack_from('<I', read_sectors(stream, fat_lba + sector), offset)[0] & 0x0fffffff
    return {'clusters': root_clusters, 'short_directories': directories, 'end_marker_lba': None}


def inspect_disk(path):
    with path.open('rb') as stream:
        mbr = read_sectors(stream, 0)
        start, size = unpack_from('<II', mbr, 454)
        if mbr[-2:] != b'\x55\xaa' or not start or not size or (start + size) * 512 > fstat(stream.fileno()).st_size:
            raise ValueError('Expected a populated DiskA MBR entry')
        boot = read_sectors(stream, start)
        bytes_per_sector, cluster, reserved, fats = unpack_from('<HBHB', boot, 11)
        fat_size, flags, version, root, info, backup = unpack_from('<IHHIHH', boot, 36)
        total = unpack_from('<H', boot, 19)[0] or unpack_from('<I', boot, 32)[0]
        root_offset = reserved + fats * fat_size
        active_fat = flags & 15 if flags & 0x80 else 0
        if (bytes_per_sector != 512 or not cluster or not reserved or fats != 2 or not fat_size
                or not root_offset < total <= size or not 2 <= root < 2 + (total - root_offset) // cluster
                or not 0 < info < reserved or backup >= reserved or boot[-2:] != b'\x55\xaa'
                or active_fat >= fats or unpack_from('<H', boot, 22)[0] != 0):
            raise ValueError('Expected two FAT32 tables and bounded DiskA BPB offsets')
        info_sector = read_sectors(stream, start + info)
        root_lba = start + root_offset + (root - 2) * cluster
        second_boot = read_sectors(stream, start + backup) if backup else None
        fat_first = [read_sectors(stream, start + reserved + index * fat_size) for index in range(fats)]
        first_dir = read_sectors(stream, root_lba)
        directory = root_directory(stream, start + root_offset, cluster, start + reserved + active_fat * fat_size,
                                   min(1 + (total - root_offset) // cluster, fat_size * 128 - 1), root)
    info_signatures = [info_sector[:4].hex(), info_sector[484:488].hex(), info_sector[-4:].hex()]
    summary = dict(mbr_entry=mbr[446:462].hex(), mbr_type=mbr[450], start=start, partition_sectors=size,
                   total_bpb_sectors=total, hidden_sectors=unpack_from('<I', boot, 28)[0],
                   cluster_sectors=cluster, reserved=reserved, fat_sectors=fat_size, flags=flags, version=version, active_fat=active_fat,
                   data_clusters=(total - root_offset) // cluster, root_cluster=root, root_lba=root_lba,
                   marker=boot[82:90].decode('ascii', errors='replace'), backup=backup,
                   backup_matches_primary=second_boot == boot, fsinfo=info, fsinfo_signatures=info_signatures,
                   fsinfo_hints=unpack_from('<II', info_sector, 488),
                   fat_initial_entries=[unpack_from('<4I', sector) for sector in fat_first],
                   root_first_entry=first_dir[:32].hex(), root_directory=directory)
    return summary, boot, info_sector


def load_text(address, data):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(address, (len(data) + 4095) & ~4095)
    cpu.mem_write(address, data)
    cpu.mem_map(0x20000000, 0x3000)
    cpu.reg_write(UC_ARM_REG_SP, 0x20002f00)
    return cpu


def fat_boot_test(address, text, sector):
    """Run the inner classic FAT detector used by both detection and mount."""
    cpu = load_text(address, text)
    stop = 0x20002000
    cpu.mem_write(0x20000000, sector)
    cpu.reg_write(UC_ARM_REG_R1, 0x20000000)
    cpu.reg_write(UC_ARM_REG_R2, 512)
    cpu.reg_write(UC_ARM_REG_LR, stop)
    cpu.emu_start(address + 0x2a30, stop, count=300)
    if cpu.reg_read(UC_ARM_REG_PC) != stop:
        raise ValueError('The FAT detector did not return')
    return cpu.reg_read(UC_ARM_REG_R0)


def formatter_record_test(address, text, geometry, info):
    """Execute only the stock boot-field stores and FSInfo construction."""
    cpu = load_text(address, text)
    scratch = 0x20000000
    cpu.mem_write(scratch, bytes([0xa5]) * 512)
    cpu.reg_write(UC_ARM_REG_SB, scratch)
    cpu.reg_write(UC_ARM_REG_R5, geometry['fat_sectors'])
    cpu.emu_start(address + 0x2228, address + 0x228c, count=80)
    if cpu.reg_read(UC_ARM_REG_PC) != address + 0x228c:
        raise ValueError('The formatter did not complete the expected BPB stores')
    values = unpack_from('<IHHIHH', cpu.mem_read(scratch + 36, 16))
    expected = (geometry['fat_sectors'], geometry['flags'], geometry['version'], geometry['root_cluster'],
                geometry['fsinfo'], geometry['backup'])
    if values != expected:
        raise ValueError('The formatter stores did not match the emergency BPB')
    cpu.mem_write(scratch, bytes(512))
    cpu.reg_write(UC_ARM_REG_SL, scratch)
    cpu.reg_write(UC_ARM_REG_R4, 0xff)
    cpu.emu_start(address + 0x2364, address + 0x23c8, count=50)
    if (cpu.reg_read(UC_ARM_REG_PC) != address + 0x23c8 or cpu.mem_read(scratch, 512) != info
            or cpu.reg_read(UC_ARM_REG_R1) != geometry['fsinfo']):
        raise ValueError('The constructed FSInfo block did not match the emergency image')
    stack = 0x20001000
    cpu.reg_write(UC_ARM_REG_SP, stack)
    cpu.mem_write(stack + 0x5c, pack('<I', 512))
    effective_flags = {}
    for flags in (0, 1, 2, 3):
        cpu.reg_write(UC_ARM_REG_R3, flags)
        cpu.emu_start(address + 0x1d8c, address + 0x1da0, count=5)
        if cpu.reg_read(UC_ARM_REG_PC) != address + 0x1da0:
            raise ValueError('The formatter did not reach the expected option boundary')
        effective_flags[flags], = unpack_from('<I', cpu.mem_read(stack + 0x28, 4))
    return {'fat32_fields': values, 'fsinfo_matches_all_512_bytes': True, 'fsinfo_write_lba': geometry['fsinfo'],
            'effective_format_flags': effective_flags}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('normal', type=Path)
    parser.add_argument('emergency', type=Path)
    args = parser.parse_args()
    normal, normal_boot, _ = inspect_disk(args.normal)
    emergency, emergency_boot, info = inspect_disk(args.emergency)
    rom, read = inspect_rom(ROM_PATH.read_bytes(), include_reader=True)
    module, = (row for row in rom['contents'] if row['name'].casefold() == 'exfat.dll')
    _, _, sections = module_headers(module, read)
    length, _, stored, source, address, _, _ = next(section for section in sections if section[1] == 0x1000)
    text = read(source, min(length, stored))[0]
    normal['stock_fat_detector'] = fat_boot_test(address, text, normal_boot)
    emergency['stock_fat_detector'] = fat_boot_test(address, text, emergency_boot)
    # One in-memory control verifies that a failed detection is observable.
    broken = emergency_boot[:-2] + bytes(2)
    print(json.dumps({'normal': normal, 'emergency': emergency, 'invalid_signature_control':
                      fat_boot_test(address, text, broken), 'exfat_text_sha256': sha256(text).hexdigest(),
                      'formatter': formatter_record_test(*formatter_text(rom, read), emergency, info)}, indent=2))


if __name__ == '__main__':
    main()

