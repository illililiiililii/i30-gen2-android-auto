"""Compare the pinned stock TFAT guard with a disposable MMC sector transfer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryFile

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SB)

from emulate_gd13my import ROM_PATH
from gd13my_mmio import ReadOnlyHsMmc
from inspect_ce import inspect_rom, module_headers
from inspect_firmware import pe
from phase1_rom import expand
from view_gd13my import DISK_START_LBA


def run_guard(data, relative, payload):
    image = pe(data)
    base = int(image['image_base'], 16)
    buffer = 0x20000000
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x20000)
    cpu.mem_map(buffer, 0x1000)
    for section in image['sections']:
        start = section['raw_pointer']
        cpu.mem_write(base + section['rva'], data[start:start + section['raw_size']])
    cpu.mem_write(buffer, payload)
    cpu.reg_write(UC_ARM_REG_R4, buffer)
    cpu.reg_write(UC_ARM_REG_R6, relative)

    def skip_logger(cpu, _address, _size, _data):
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def finish(cpu, _address, _size, _data):
        cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, skip_logger, begin=base + 0xEF7C, end=base + 0xEF7C)
    # 0x11A60 precedes two additional checks. Stop after all three, before any I/O.
    for end in (0x11B40, 0x11CAC):
        cpu.hook_add(UC_HOOK_CODE, finish, begin=base + end, end=base + end)
    cpu.emu_start(base + 0x119F0, base + 0x20000, count=128)
    pc = cpu.reg_read(UC_ARM_REG_PC) - base
    if pc == 0x11B40:
        return 'continued'
    if pc == 0x11CAC:
        return hex(cpu.reg_read(UC_ARM_REG_R0))
    raise ValueError(f'Stock guard did not reach an expected boundary: {pc:#x}')


def run_mmc(physical, payload):
    with TemporaryFile() as image:
        image.truncate((physical - DISK_START_LBA + 1) * 512)
        mmc = ReadOnlyHsMmc(image, first_lba=DISK_START_LBA, writable_lbas=(0, physical + 1))
        mmc.write(0x10C, 4, 7 << 24)  # Select the card into transfer state.
        mmc.write(0x104, 4, 512)
        mmc.write(0x108, 4, physical)
        mmc.write(0x10C, 4, (24 << 24) | (1 << 21))
        for offset in range(0, 512, 4):
            mmc.write(0x120, 4, unpack_from('<I', payload, offset)[0])
        return dict(mmc.write_outcomes), mmc.overlay.get(physical) == payload


def rom_file(index, read, name):
    row, = (row for row in index['contents'] if row['name'].casefold() == name)
    data = read(row['stored_va'], row['packed'])[0]
    return expand(data, row['unpacked']) if row['packed'] < row['unpacked'] else data


def partition_start_branch(index, read):
    row, = (row for row in index['contents'] if row['name'].casefold() == 'mspart.dll')
    _, _, sections = module_headers(row, read)
    _, rva, size, source, va, _, _ = next(section for section in sections if section[1] == 0x1000)
    code = read(source, size)[0]
    base, store = va - rva, 0x20000000
    literal = unpack_from('<I', code, 0x1404 - rva)[0] - va
    key = 'SkipSector1'.encode('utf-16le') + bytes(2)
    if code[literal:literal + len(key)] != key:
        raise ValueError('Unexpected MSPART registry literal')
    starts = []
    for flags in (1, 5):  # PrimaryPart, then PrimaryPart plus SkipSector1.
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(va, 0x5000)
        cpu.mem_write(va, code)
        cpu.mem_map(store, 0x1000)
        cpu.mem_write(store + 0x24, pack('<I', flags))
        cpu.reg_write(UC_ARM_REG_R8, store)
        cpu.reg_write(UC_ARM_REG_R7, 1)
        cpu.reg_write(UC_ARM_REG_SB, 0)
        cpu.emu_start(base + 0x3164, base + 0x3180, count=16)
        if cpu.reg_read(UC_ARM_REG_PC) != base + 0x3180:
            raise ValueError('MSPART did not reach the expected branch boundary')
        starts.append(cpu.reg_read(UC_ARM_REG_R7))
    if starts != [1, 2]:
        raise ValueError(f'Unexpected MSPART start-sector branch: {starts}')
    return {'module_text_sha256': sha256(code).hexdigest(), 'registry_value': 'SkipSector1',
            'native_branch_start_lbas': starts,
            'rom_hives_containing_value_name': [name for name in ('boot.hv', 'default.hv', 'user.hv')
                                                if key[:-2] in rom_file(index, read, name)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('journal', type=Path, help='Existing emergency recovery RAM sector journal')
    parser.add_argument('serial', type=Path, help='Serial log from the same recovery run')
    args = parser.parse_args()
    index, read = inspect_rom(ROM_PATH.read_bytes(), include_reader=True)
    driver = rom_file(index, read, 'movidisk.dll')
    ordinary = b'INSTALLA   ' + bytes(501)  # FAT directory name bytes and unused test padding.
    format_sector = b'TFAT  ' + bytes(506)
    sectors = [4097, 4098, 4112, 4113, 4114]
    cases = [{'relative_lba': sector, 'ordinary': run_guard(driver, sector, ordinary),
              'format_prefix': run_guard(driver, sector, format_sector)} for sector in sectors]
    expected = ['continued', '0x800003ec', '0x800003ec', '0x800003ec', 'continued']
    if [row['ordinary'] for row in cases] != expected or any(row['format_prefix'] != 'continued' for row in cases):
        raise ValueError(f'Unexpected native guard result: {cases}')
    physical = DISK_START_LBA + 4113
    outcomes, matches = run_mmc(physical, ordinary)
    if outcomes != {'started': 1, 'completed': 1} or not matches:
        raise ValueError('The standalone MMC did not complete the sector')
    with args.journal.open('rb') as stream:
        recorded = set()
        while chunk := stream.read(516 * 1024):
            if len(chunk) % 516:
                raise ValueError('Incomplete journal sector')
            recorded.update(unpack_from('<I', chunk, i)[0] for i in range(0, len(chunk), 516))
    serial = args.serial.read_bytes()
    rejects = serial.count(b'Disk write error(4113, 1) = 0x800003ec')
    if not rejects or physical in recorded or not {physical - 1, physical + 1}.issubset(recorded):
        raise ValueError('Serial log and journal do not show the expected adjacent-sector contrast')
    print(json.dumps({'driver_sha256': sha256(driver).hexdigest(), 'relative_lba': 4113,
                      'physical_lba': physical, 'native_arm': cases, 'mmc_outcomes': outcomes,
                      'mmc_payload_verified': matches, 'serial_rejections': rejects,
                      'complete_journal_sectors': len(recorded), 'journal_has_target': False,
                      'journal_has_both_neighbors': True,
                      'mspart': partition_start_branch(index, read)}, indent=2))


if __name__ == '__main__':
    main()
