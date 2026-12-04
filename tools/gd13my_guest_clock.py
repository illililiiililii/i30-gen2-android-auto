"""The optional, read-only UTC mailbox on the GD13MY emulator's DiskA."""

from datetime import datetime, timezone
import struct

UTC_PATH = '/Application/NAVI/i30-emu-utc.bin'
UTC_PLACEHOLDER = b'I30UTC00' + bytes(16)


def utc_mailbox():
    now = datetime.now(timezone.utc)
    return struct.pack('<8s8H', b'I30UTC01', now.year, now.month, (now.weekday() + 1) % 7, now.day,
                       now.hour, now.minute, now.second, now.microsecond // 1000)


def install_test_filetime(run):
    """Supply host UTC at the guest FILETIME API in an isolated test run."""
    from time import time_ns
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
    from gd13my_arm import translate
    from phase1_rom import inspect_rom, module_details

    rom, read = inspect_rom(run.image, include_reader=True)
    alias = int(rom['address_alias_delta'], 16)
    calls = []

    def filetime(cpu, address, _size, expected):
        code = translate(cpu, address)
        if code is None or code.physical != expected:
            return
        pointer = cpu.reg_read(UC_ARM_REG_R0)
        # A regular FILETIME output is an aligned pair of writable DWORDs.
        if not pointer or pointer & 3:
            raise ValueError('Invalid guest FILETIME result pointer')
        buffer = struct.pack('<Q', time_ns() // 100 + 116444736000000000)
        for offset in (0, 4):
            target = translate(cpu, pointer + offset)
            if target is None or target.physical is None or not run.contains_ram(target.physical, 4):
                raise ValueError('Guest FILETIME result is outside RAM')
            cpu.mem_write(target.physical, buffer[offset:offset + 4])
        if not calls:
            calls.append(address)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    installed = 0
    for row in rom['contents']:
        if row['name'] not in ('coredll.dll', 'k.coredll.dll'):
            continue
        module = module_details(row, read)
        for export in module['exports']:
            if export['name'] != 'GetSystemTimeAsFileTime':
                continue
            rva = int(export['rva'], 16) & ~1
            for section in module['sections']:
                offset = rva - int(section['rva'], 16)
                flags = int(section['flags'], 16)
                if (0 <= offset < min(section['size'], section['stored_bytes'])
                        and flags & 0x20000000 and not flags & 0x2000):
                    address = int(section['runtime_va'], 16) + offset
                    physical = int(section['stored_va'], 16) - alias + offset
                    run.cpu.hook_add(UC_HOOK_CODE, filetime, physical, begin=address, end=address)
                    installed += 1
                    break
    if not installed:
        raise ValueError('No XIP FILETIME export matched the bench ROM')
    return calls
