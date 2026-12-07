"""Check the built GD13MY navigation trampoline against isolated WinCE API inputs."""

import argparse
from collections import Counter
import json
from pathlib import Path
from struct import pack

import pefile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R9,
                               UC_ARM_REG_R11, UC_ARM_REG_SP)

from inspect_ce_pe import rom_exports
from patch_gd13my_settings import MENU_RECT


def run_case(image, imports, messages, files, *, module=0, load_result=0, popup=0):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base = image.OPTIONAL_HEADER.ImageBase
    cpu.mem_map(base, image.OPTIONAL_HEADER.SizeOfImage)
    cpu.mem_write(base, image.get_memory_mapped_image())
    scratch, stop = 0x20000000, 0xab8dc
    cpu.mem_map(scratch, 0x3000)
    api = {0x2d030c: 'GetModuleHandleW', 0x2cf114: 'LoadLibraryW', 0x283ea8: 'FindWindowW'}
    for i, name in enumerate(('GetTickCount', 'GetFileAttributesW', 'GetProcAddressW', 'DispatchMessageW')):
        address = scratch + 4 * i
        cpu.mem_write(imports[name], pack('<I', address))
        api[address] = name

    calls = Counter()
    now = 0

    def call_win32(_, address, _size, _data):
        name = api[address]
        calls[name] += 1
        result = 0
        if name == 'GetTickCount':
            result = now
        elif name == 'GetModuleHandleW':
            result = module
        elif name == 'FindWindowW':
            result = popup
        elif name == 'LoadLibraryW':
            result = load_result
        elif name == 'GetFileAttributesW':
            pointer = cpu.reg_read(UC_ARM_REG_R0)
            literal = cpu.mem_read(pointer, 48)
            end = next(i for i in range(0, len(literal), 2) if literal[i:i + 2] == b'\0\0')
            result = files.get(literal[:end].decode('utf-16le'), 0xffffffff)
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for address in api:
        cpu.hook_add(UC_HOOK_CODE, call_win32, begin=address, end=address)
    x, y = MENU_RECT[:2]
    for message, now in messages:
        msg, stack = scratch + 0x100, scratch + 0x2800
        cpu.mem_write(msg, pack('<4I', 10, message, 0, (x + 1) | (y + 1) << 16))
        cpu.reg_write(UC_ARM_REG_R9, msg)
        cpu.reg_write(UC_ARM_REG_R11, 24)
        cpu.reg_write(UC_ARM_REG_SP, stack)
        cpu.emu_start(0xab8d8, stop, count=600)
        if cpu.reg_read(UC_ARM_REG_PC) != stop or cpu.reg_read(UC_ARM_REG_SP) != stack:
            raise ValueError('The trampoline did not return to stock dispatch with its stack intact')
    return dict(calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('navigation', type=Path, help='Built native-projection GDdNavi.exe')
    args = parser.parse_args()
    image = pefile.PE(str(args.navigation))
    symbols = rom_exports()
    names = {symbols[name]: name for name in ('GetTickCount', 'GetFileAttributesW',
                                              'GetProcAddressW', 'DispatchMessageW')}
    imports = {names[row.ordinal]: row.address for dll in image.DIRECTORY_ENTRY_IMPORT
               if dll.dll.lower() == b'coredll.dll' for row in dll.imports if row.ordinal in names}
    boot, auto, safe = ('\\DiskA\\' + name for name in ('i30boot.opt', 'i30auto.opt', 'i30-aa-safe.opt'))
    paint, timer = 0x0f, 0x113
    cases = {
        'default': ([(paint, 1000), (timer, 1030), (paint, 2000)], {}, {}, (0, 0, 6)),
        'directory_marker': ([(paint, 1000)], {boot: 0x10}, {}, (0, 0, 3)),
        'safe_mode': ([(paint, 1000)], {boot: 0x20, auto: 0x20, safe: 0x20}, {}, (0, 0, 1)),
        'failed_load': ([(paint, 1000), (timer, 1050), (paint, 2000)], {boot: 0x20}, {}, (2, 0, 4)),
        'missing_export': ([(paint, 1000)], {auto: 0x20}, {'load_result': 1}, (1, 1, 3)),
        'already_loaded': ([(paint, 1000)], {}, {'module': 1}, (0, 1, 0)),
        'stock_touch_after_projection': ([(0x201, 1000)], {}, {'module': 1}, (0, 0, 0)),
        'map_touch_with_projection': ([(0x201, 1000)], {}, {'module': 1, 'popup': 20}, (0, 1, 0)),
        'manual_release': ([(0x201, 1000), (0x202, 1030)], {}, {}, (1, 0, 1)),
        'manual_safe_mode': ([(0x201, 1000), (0x202, 1030)], {safe: 0x20}, {}, (0, 0, 1)),
    }
    results = {}
    for name, (messages, files, settings, expected) in cases.items():
        calls = run_case(image, imports, messages, files, **settings)
        actual = tuple(calls.get(api, 0) for api in ('LoadLibraryW', 'GetProcAddressW', 'GetFileAttributesW'))
        if actual != expected:
            raise ValueError(f'{name}: unexpected navigation API calls {calls}')
        results[name] = calls
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
