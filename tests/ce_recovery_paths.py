"""Cross-check stock .061 ARM launchers, with no device access or firmware writes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
import pefile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_recovery_preflight import ROM_SHA256
from phase1_rom import expand, inspect_rom, module_details, module_headers
from verify_gd13my_oem_recovery import recovery_launcher, startup_image

BASE = 0x10000
STOP = 0x800000


def gpio_query(image, reply, *, can_open=True, success=True):
    """Run the actual startup query. The fake device only supplies a DWORD."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, len(image))
    cpu.mem_write(BASE, bytes(image))
    cpu.mem_map(STOP, 0x4000)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    cpu.reg_write(UC_ARM_REG_SP, STOP + 0x3000)
    calls = []

    def hook(_, pc, _size, _data):
        a = cpu.reg_read(UC_ARM_REG_R0)
        value = 1
        if pc == 0x11fe0:
            if cpu.mem_read(a, 12) != 'GIO1:\0'.encode('utf-16-le'):
                raise ValueError('Unexpected device')
            value = 7 if can_open else 0xffffffff
            calls.append('open')
        elif pc == 0x11fc0:
            cmd, ptr, size = (cpu.reg_read(r) for r in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
            out, cap = unpack_from('<II', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 8))
            if (a, cmd, size, cap, cpu.mem_read(ptr, 4)) != (7, 0x220c0c, 4, 4, pack('<I', 2)):
                raise ValueError('Unexpected input')
            cpu.mem_write(out, pack('<I', reply))
            value = int(success)
            calls.append('query')
        elif pc == 0x11fb0:
            calls.append('close')
        elif pc != 0x11fd0:
            return
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x11894, STOP, count=200)
    raw = cpu.reg_read(UC_ARM_REG_R0)
    if cpu.reg_read(UC_ARM_REG_PC) != STOP or raw != (reply if can_open and success else 0):
        raise ValueError('Unexpected query result')
    # Execute the cmp and conditional branch in their actual caller.
    cpu.emu_start(0x11d10, 0, count=2)
    branch = cpu.reg_read(UC_ARM_REG_PC)
    if branch != (0x11d18 if raw == 1 else 0x11e0c):
        raise ValueError('Unexpected recovery branch')
    return dict(opened=can_open, success=success, reply=reply, result=raw, branch=hex(branch), calls=calls)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rom', type=Path)
    p.add_argument('recovery', type=Path)
    args = p.parse_args()
    image = args.rom.read_bytes()
    if (sha256(image).hexdigest() != ROM_SHA256 or
            sha256(args.recovery.read_bytes()).hexdigest() !=
            '3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770'):
        raise ValueError('Requires the pinned .061 inputs')
    rom, read = inspect_rom(image, include_reader=True)
    rows = {r['name']: r for r in rom['contents'] if r['kind'] == 'module'}
    core = module_details(rows['coredll.dll'], read)
    exports = {e['ordinal']: int(core['virtual_base'], 16) + int(e['rva'], 16) for e in core['exports']}
    row = rows['AVNRecovery.exe']
    info = module_details(row, read)
    native = bytearray(info['virtual_size'])
    for size, rva, stored, addr, runtime, flags, _ in module_headers(row, read)[2]:
        if not stored:
            continue
        if runtime != BASE + rva or rva + size > len(native):
            raise ValueError('Unexpected XIP layout')
        buf = read(addr, stored if flags & 0x2000 else min(size, stored))[0]
        if flags & 0x2000:
            buf = expand(buf, int.from_bytes(buf[:3], 'little'))
        if len(buf) > size:
            raise ValueError('Section overflow')
        native[rva:rva + len(buf)] = buf
    exe = pefile.PE(data=args.recovery.read_bytes())
    if (exe.OPTIONAL_HEADER.ImageBase != BASE or
            exe.OPTIONAL_HEADER.AddressOfEntryPoint != int(info['entry_rva'], 16) or
            exe.get_memory_mapped_image()[0x137c:0x1524] != native[0x137c:0x1524]):
        raise ValueError('Recovery code mismatch')
    library, = exe.DIRECTORY_ENTRY_IMPORT
    if library.dll.lower() != b'coredll.dll' or len(library.imports) != 33:
        raise ValueError('Unexpected imported library')
    for symbol in library.imports:
        target, = unpack_from('<I', native, symbol.address - BASE)
        if exports[symbol.ordinal] != target:
            raise ValueError('Resolved ordinal mismatch')
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    edges = {hex(ins.address): ins.op_str for ins in md.disasm(native[0x137c:0x1524], 0x1137c)
             if ins.mnemonic == 'bl'}
    if edges.get('0x114b8') != '#0x116d4' or edges.get('0x114dc') != '#0x116d4':
        raise ValueError('Unexpected ARM shell branches')
    old = recovery_launcher(args.recovery, retained_temp=True)
    missing = recovery_launcher(args.recovery)
    if (missing[:-1] != old or old[-1] != ['shell_execute', r'\temp\install.exe', '/emergency']
            or missing[-1][1] != r'\Windows\explorer.exe'):
        raise ValueError('Unexpected copy failure path')
    startup = startup_image(args.rom)
    options = [gpio_query(startup, v) for v in (0, 1, 2, 0xffffffff)]
    options.extend([gpio_query(startup, 1, can_open=False), gpio_query(startup, 1, success=False)])
    print(json.dumps(dict(rom_modules=rom['module_count'], imports=len(library.imports),
                          arm_calls=edges, no_source=missing, retained_temp_double=old,
                          gpio=options), indent=2))


if __name__ == '__main__':
    main()
