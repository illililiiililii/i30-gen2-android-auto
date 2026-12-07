"""Trace the GD13MY .061 FAT format options supplied by the storage profile."""

import argparse
from hashlib import sha256
import json
from struct import pack, unpack_from

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2)
from emulate_gd13my import ROM_PATH
from inspect_ce import inspect_rom, module_headers
from probe_gd13my_boot_records import load_text
from probe_gd13my_tfat_guard import expand


def format_profile(address, text, values):
    cpu = load_text(address, text)
    stop, disk = 0x20002000, 0x20000018
    registry, passed = {}, {}

    def return_from(value):
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def hook(_, pc, _size, _state):
        r0, r1, r2 = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == address + 0x13620:
            # Stock memset import as used by FSD_FormatVolume to initialize FORMAT_PARAMS.
            if r1 or r2 != 0x38:
                raise ValueError('Unexpected native format initialization')
            cpu.mem_write(r0, bytes(r2))
            return_from(r0)
        elif pc == address + 0x12dbc:
            if r0 != disk:
                raise ValueError('Unexpected native storage context')
            data = bytes(cpu.mem_read(r1, 64))
            limit = next(i for i in range(0, len(data), 2) if data[i:i + 2] == b'\0\0')
            name = data[:limit].decode('utf-16le')
            registry[name] = value = values.get(name)
            if value is not None:
                cpu.mem_write(r2, pack('<I', value))
            return_from(int(value is not None))
        else:
            if r0 != disk:
                raise ValueError('Unexpected native formatter handle')
            names = ('structure_size', 'cluster_bytes', 'root_entries', 'fat_version', 'fat_copies', 'flags')
            passed.update(zip(names, unpack_from('<6I', cpu.mem_read(r1, 24)), strict=True))
            return_from(73)

    for offset in (0x13620, 0x12dbc, 0x12dcc):
        cpu.hook_add(UC_HOOK_CODE, hook, begin=address + offset, end=address + offset)
    cpu.reg_write(UC_ARM_REG_R0, disk)
    cpu.reg_write(UC_ARM_REG_LR, stop)
    cpu.emu_start(address + 0x23c8, stop, count=250)
    if cpu.reg_read(UC_ARM_REG_PC) != stop or cpu.reg_read(UC_ARM_REG_R0) != 73 or passed.get('structure_size') != 60:
        raise ValueError('FSD_FormatVolume did not forward the format result')
    return {'registry_reads': registry, 'formatter_input': passed}



def stock_fat32_clusters(module, read):
    """Execute Fatutil's actual cluster selector for each capacity band."""
    _, _, sections = module_headers(module, read)
    size, _, stored, source, address, _, _ = next(row for row in sections if row[1] == 0x1000)
    text = read(source, min(size, stored))[0]
    table, = unpack_from('<I', text, 0x1bdc)
    _, _, stored, source, data_address, _, _ = next(
        row for row in sections if row[4] <= table < row[4] + row[0])
    data = expand(read(source, stored)[0], 0x400)
    base = table - data_address + 0x68
    bands = [unpack_from('<IB', data, base + 8 * i) for i in range(4)]
    if bands[-1][0] != 0xffffffff:
        raise ValueError('Unexpected native FAT32 capacity table')

    cpu = load_text(address, text)
    cpu.mem_map(data_address, 0x1000)
    cpu.mem_write(data_address, data)

    def divide(_, _pc, _size, _user):
        divisor, dividend = cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1)
        quotient, remainder = divmod(dividend, divisor)
        cpu.reg_write(UC_ARM_REG_R0, quotient)
        cpu.reg_write(UC_ARM_REG_R1, remainder)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    divide32 = address + 0x6054
    cpu.hook_add(UC_HOOK_CODE, divide, begin=divide32, end=divide32)
    samples = {}
    stops = sorted({524287, *(limit for limit, _ in bands),
                    *(limit + 1 for limit, _ in bands[:-1])})
    for sectors in stops:
        stop = 0x20002000
        cpu.reg_write(UC_ARM_REG_R0, 32)
        cpu.reg_write(UC_ARM_REG_R1, sectors)
        cpu.reg_write(UC_ARM_REG_R2, 512)
        cpu.reg_write(UC_ARM_REG_LR, stop)
        cpu.emu_start(address + 0x1b1c, stop, count=100)
        chosen = cpu.reg_read(UC_ARM_REG_R0)
        if cpu.reg_read(UC_ARM_REG_PC) != stop or chosen != next(n for limit, n in bands if sectors <= limit):
            raise ValueError('Native cluster selector differs from its FAT32 capacity table')
        samples[sectors] = chosen
    return {'bands': [{'maximum_sectors': limit, 'cluster_sectors': count} for limit, count in bands],
            'native_samples': samples}



def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    index, read = inspect_rom(ROM_PATH.read_bytes(), include_reader=True)
    module, = (row for row in index['contents'] if row['name'].casefold() == 'exfat.dll')
    _, _, sections = module_headers(module, read)
    size, _, stored, source, address, _, _ = next(row for row in sections if row[1] == 0x1000)
    text = read(source, min(size, stored))[0]
    base = {'FormatTfat': 1, 'Flags': 0x14}
    cases = {
        'tfat_only': base,
        'tfat_cluster_8kib': base | {'FormatClusterSize': 8192},
        'tfat_cluster_16kib': base | {'FormatClusterSize': 16384},
        'tfat32_cluster_16kib': base | {'FormatClusterSize': 16384, 'FormatFatVersion': 32},
    }
    result = {name: format_profile(address, text, values) for name, values in cases.items()}
    for name, values in cases.items():
        native = result[name]['formatter_input']
        if (native['cluster_bytes'] != values.get('FormatClusterSize', 0)
                or native['fat_version'] != values.get('FormatFatVersion', 0)
                or not native['flags'] & 2
                or native['flags'] != result['tfat_only']['formatter_input']['flags']):
            raise ValueError(f'Unexpected native format options for {name}')
    selectors = {row['name']: stock_fat32_clusters(row, read) for row in index['contents']
                 if row['name'].casefold() in ('fatutil.dll', 'k.fatutil.dll')}
    if len(selectors) != 2:
        raise ValueError('Missing user-mode or kernel FAT formatter')
    print(json.dumps({'exfat_text_sha256': sha256(text).hexdigest(), 'cases': result,
                      'fat32_cluster_selectors': selectors}, indent=2))


if __name__ == '__main__':
    main()
