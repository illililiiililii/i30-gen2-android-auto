"""Run the stock GD13MY FAT32 metadata sizing routine without disk I/O."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP)

from emulate_gd13my import ROM_PATH
from inspect_ce import inspect_rom, module_headers
from inspect_firmware import pe
from probe_gd13my_tfat_guard import rom_file, run_guard
from view_gd13my import DISK_START_LBA


def formatter_text(index, read):
    module, = (row for row in index['contents'] if row['name'].casefold() == 'k.fatutil.dll')
    _, _, sections = module_headers(module, read)
    size, _, raw_size, source, address, _, _ = next(section for section in sections if section[1] == 0x1000)
    return address, read(source, min(size, raw_size))[0]


def load_driver(driver):
    image = pe(driver)
    base = int(image['image_base'], 16)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x20000)
    for section in image['sections']:
        start = section['raw_pointer']
        cpu.mem_write(base + section['rva'], driver[start:start + section['raw_size']])
    return cpu, base


def driver_exposed_capacity(driver, physical_sectors):
    """Run the high-capacity initialization branch up to its debug call."""
    cpu, base = load_driver(driver)
    context = 0x20000000
    cpu.mem_map(context, 0x1000)
    cpu.mem_write(context + 0x50, pack('<I', 0x40000000))
    cpu.mem_write(context + 0xb8, pack('<I', physical_sectors))
    cpu.reg_write(UC_ARM_REG_R4, context)
    cpu.emu_start(base + 0x103a4, base + 0x103c0, count=16)
    if cpu.reg_read(UC_ARM_REG_PC) != base + 0x103c0:
        raise ValueError('Unexpected high-capacity initialization branch')
    return cpu.reg_read(UC_ARM_REG_R5)


def driver_ioctl_dispatch(driver, ioctl):
    """Return the first native handler boundary reached by the driver dispatcher."""
    cpu, base = load_driver(driver)
    stack = 0x20000000
    cpu.mem_map(stack, 0x1000)
    cpu.reg_write(UC_ARM_REG_SP, stack + 0x800)
    cpu.reg_write(UC_ARM_REG_R4, ioctl)

    def stop(cpu, _address, _size, _unused):
        cpu.emu_stop()

    outcomes = {0xeb64: 'buffered_handler', 0xec00: 'unknown_ioctl'}
    for rva in outcomes:
        cpu.hook_add(UC_HOOK_CODE, stop, begin=base + rva, end=base + rva)
    cpu.emu_start(base + 0xea90, base + 0xed00, count=70)
    rva = cpu.reg_read(UC_ARM_REG_PC) - base
    if rva not in outcomes:
        raise ValueError(f'Unexpected driver handler boundary: {rva:#x}')
    return outcomes[rva]


def partition_type_selection(index, read, bytes_per_sector, lengths):
    """Run mspart's default MBR type selection with only its division import stubbed."""
    module, = (row for row in index['contents'] if row['name'].casefold() == 'mspart.dll')
    _, _, sections = module_headers(module, read)
    size, rva, raw_size, source, address, _, _ = next(section for section in sections if section[1] == 0x1000)
    base = address - rva
    code = read(source, min(size, raw_size))[0]
    division_slot, = unpack_from('<I', code, 0x2c04 - rva)
    if not base + 0x6000 <= division_slot < base + 0x7000:
        raise ValueError('Unexpected mspart division import')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(address, 0x6000)
    cpu.mem_write(address, code)
    scratch = 0x20000000
    cpu.mem_map(scratch, 0x2000)
    store, result, divide, stop = (scratch + offset for offset in (0x40, 0x100, 0x1f00, 0x1f04))
    cpu.mem_write(division_slot, pack('<I', divide))
    cpu.mem_write(store + 0x2c, pack('<I', bytes_per_sector))

    def divide_unsigned(cpu, _address, _size, _unused):
        quotient, remainder = divmod(cpu.reg_read(UC_ARM_REG_R1), cpu.reg_read(UC_ARM_REG_R0))
        cpu.reg_write(UC_ARM_REG_R0, quotient)
        cpu.reg_write(UC_ARM_REG_R1, remainder)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, divide_unsigned, begin=divide, end=divide)
    selected = {}
    for length in lengths:
        cpu.mem_write(result, b'\xff')
        for register, value in ((UC_ARM_REG_R0, store), (UC_ARM_REG_R1, length), (UC_ARM_REG_R2, 0),
                                (UC_ARM_REG_R3, result), (UC_ARM_REG_SP, scratch + 0x1e00),
                                (UC_ARM_REG_LR, stop)):
            cpu.reg_write(register, value)
        cpu.emu_start(base + 0x2a48, stop, count=1800)
        if cpu.reg_read(UC_ARM_REG_PC) != stop:
            raise ValueError('The stock partition type selector did not return')
        selected[length] = cpu.mem_read(result, 1)[0]
    return selected


def run_formatter(address, code, total_sectors, bytes_per_sector, cluster_sectors, reserved, fats):
    if address != 0xc02f1000:
        raise ValueError('Unexpected stock k.fatutil.dll mapping')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    scratch = 0x20000000
    cpu.mem_map(address, 0x7000)
    cpu.mem_write(address, code)
    cpu.mem_map(scratch, 0x4000)
    params, bpb, disk, stop = (scratch + offset for offset in (0x100, 0x200, 0x300, 0x3f00))
    cpu.mem_write(params + 8, pack('<II', 32, fats))
    cpu.mem_write(bpb + 2, pack('<BH', cluster_sectors, reserved))
    cpu.mem_write(disk, pack('<II', total_sectors, bytes_per_sector))
    for reg, value in ((UC_ARM_REG_R1, params), (UC_ARM_REG_R2, bpb), (UC_ARM_REG_R3, disk),
                       (UC_ARM_REG_SP, scratch + 0x3000), (UC_ARM_REG_LR, stop)):
        cpu.reg_write(reg, value)
    logged = {}

    def native_leaf(cpu, pc, _size, action):
        r0, r1, r2, r3 = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if action == 'log':
            lr = cpu.reg_read(UC_ARM_REG_LR)
            if lr == 0xc02f6a64:
                logged['partition_start_argument'] = [r1, r2]
            elif lr == 0xc02f6ad8:
                logged['alignment_adjustment'] = r1 | r2 << 32
                logged['unaligned_metadata_sectors'] = r3
        else:
            if action == 'divide32':
                result, remainder = divmod(r1, r0)
                cpu.reg_write(UC_ARM_REG_R1, remainder)
            else:
                first, second = r0 | r1 << 32, r2 | r3 << 32
                result = first // second if action == 'divide64' else first % second
                cpu.reg_write(UC_ARM_REG_R1, result >> 32)
            cpu.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for pc, action in ((0xc02f6c30, 'log'), (0xc02f7054, 'divide32'),
                       (0xc02f7064, 'divide64'), (0xc02f70b4, 'remainder64')):
        cpu.hook_add(UC_HOOK_CODE, native_leaf, action, begin=pc, end=pc)
    cpu.emu_start(0xc02f696c, stop, count=600)
    if cpu.reg_read(UC_ARM_REG_PC) != stop:
        raise ValueError('The stock formatter did not return')
    sectors_per_fat = cpu.reg_read(UC_ARM_REG_R0)
    fmt_reserved, = unpack_from('<H', cpu.mem_read(bpb + 3, 2))
    return dict(logged, reserved=fmt_reserved, sectors_per_fat=sectors_per_fat,
                metadata_sectors=fmt_reserved + fats * sectors_per_fat)


def journal_geometry(path):
    with path.open('rb') as source:
        mbr = source.read(516)
        if len(mbr) != 516 or unpack_from('<I', mbr)[0] != DISK_START_LBA or mbr[514:] != b'\x55\xaa':
            raise ValueError('Expected an emergency journal beginning with its MBR')
        start, length = unpack_from('<II', mbr, 458)
        for record in iter(lambda: source.read(516), b''):
            if len(record) != 516 or unpack_from('<I', record)[0] > DISK_START_LBA + start:
                break
            if unpack_from('<I', record)[0] == DISK_START_LBA + start:
                bpb = record[4:]
                root_cluster, = unpack_from('<I', bpb, 44)
                if bpb[510:] != b'\x55\xaa' or root_cluster < 2:
                    break
                return {'start': start, 'length': length, 'mbr_type': mbr[454],
                        'bytes': unpack_from('<H', bpb, 11)[0], 'cluster_sectors': bpb[13],
                        'reserved': unpack_from('<H', bpb, 14)[0], 'fats': bpb[16],
                        'sectors_per_fat': unpack_from('<I', bpb, 36)[0], 'root_cluster': root_cluster}
    raise ValueError('The emergency journal does not contain its BPB')


def sweep_root_clusters(address, code, driver, geometry):
    """Check whether the protected span would be inside the formatter's root marker cluster."""
    directory = b'APPLICAT   ' + bytes(501)
    marker = b'TFAT  ' + bytes(506)
    protected = set(range(4098, 4114))
    for lba in protected:
        if run_guard(driver, lba, directory) == 'continued' or run_guard(driver, lba, marker) != 'continued':
            raise ValueError('The native TFAT guard differs from the known GD13MY protected span')
    rows = []
    for cluster in (8, 16, 32, 64):
        geometry_at_cluster = run_formatter(address, code, geometry['length'], geometry['bytes'],
                                            cluster, geometry['reserved'], geometry['fats'])
        first = geometry['start'] + geometry_at_cluster['metadata_sectors'] + (geometry['root_cluster'] - 2) * cluster
        normal = first + cluster
        rows.append({'cluster_sectors': cluster, 'cluster_bytes': cluster * geometry['bytes'],
                     'metadata_sectors': geometry_at_cluster['metadata_sectors'],
                     'marker_cluster': [first, normal - 1], 'first_normal_root_sector': normal,
                     'marker_covers_protected_span': protected.issubset(range(first, normal)),
                     'native_normal_write_guard': run_guard(driver, normal, directory)})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('journal', type=Path)
    parser.add_argument('--cluster-sweep', action='store_true', help='Compare stock FAT sizing and the stock write guard without disk I/O')
    args = parser.parse_args()
    geometry = journal_geometry(args.journal)
    index, read = inspect_rom(ROM_PATH.read_bytes(), include_reader=True)
    selected_types = partition_type_selection(index, read, geometry['bytes'],
                                              (4096, 65536, geometry['length'], geometry['length'] + 1, 2097152))
    if selected_types[geometry['length']] != geometry['mbr_type']:
        raise ValueError(f'Default partition type does not match the journal: {selected_types}')
    address, code = formatter_text(index, read)
    observed = run_formatter(address, code, geometry['length'], geometry['bytes'], geometry['cluster_sectors'],
                             geometry['reserved'], geometry['fats'])
    if (observed['partition_start_argument'] != [0, 0]
            or observed['reserved'] != geometry['reserved']
            or observed['sectors_per_fat'] != geometry['sectors_per_fat']):
        raise ValueError(f'Formatter does not reproduce the journal layout: {observed}')
    root_offset = observed['metadata_sectors'] + (geometry['root_cluster'] - 2) * geometry['cluster_sectors']
    root = geometry['start'] + root_offset
    driver = rom_file(index, read, 'movidisk.dll')
    control = {hex(value): driver_ioctl_dispatch(driver, value) for value in (0x71c4c, 0x71c54)}
    if control != {'0x71c4c': 'buffered_handler', '0x71c54': 'unknown_ioctl'}:
        raise ValueError(f'Unexpected driver IOCTL behavior: {control}')
    capacities = [0x800000, 0x801000]
    reserved_prefixes = [size - driver_exposed_capacity(driver, size) for size in capacities]
    if reserved_prefixes != [DISK_START_LBA] * 2:
        raise ValueError(f'Unexpected high-capacity device prefix: {reserved_prefixes}')
    report = {'formatter_text_sha256': sha256(code).hexdigest(), 'mbr_bpb': geometry,
                      'default_mbr_types_by_sector_count': {size: hex(value) for size, value in selected_types.items()},
                      'native_formatter': observed, 'native_driver_dispatch': control,
                      'capacity_inputs': capacities, 'driver_reserved_prefixes': reserved_prefixes,
                      'recorded_root_first_sector': root,
                      'next_cluster_first_sector': root + geometry['cluster_sectors'],
                      'root_at_partition_start_2_with_same_metadata': 2 + root_offset}
    if args.cluster_sweep:
        report['cluster_sweep'] = sweep_root_clusters(address, code, driver, geometry)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
