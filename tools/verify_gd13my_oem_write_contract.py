"""Exercise the .061 APP writer's error and progress branches using an ARM API fixture."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

import pefile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R11, UC_ARM_REG_SP,
)


INSTALLER_SHA = 'cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a'
WRITE_LOOP = 0x1c0bc
WRITE_ERROR_LOG = 0x1c24c
WRITE_LOOP_COMPLETE = 0x1c25c
PROGRESS_CALLS = {0x1c128, 0x1c144, 0x1c170, 0x1c190, 0x1c1ac, 0x1c1b8}


def native_write(program, responses):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base, size = program.OPTIONAL_HEADER.ImageBase, program.OPTIONAL_HEADER.SizeOfImage
    cpu.mem_map(base, size)
    cpu.mem_write(base, program.get_memory_mapped_image())
    scratch = 0x800000
    cpu.mem_map(scratch, 0x10000)
    stack, writer, source = (scratch + offset for offset in (0x9000, 0x100, 0x4000))

    def put(address, value):
        cpu.mem_write(address, pack('<I', value))

    def reg(which):
        return cpu.reg_read(which)

    def result(value):
        cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, reg(UC_ARM_REG_LR))

    put(writer + 0x20, 0x41)
    put(writer + 0x24, scratch + 0x2000)
    put(stack + 0x20, scratch + 0x3000)
    for which, value in ((UC_ARM_REG_SP, stack), (UC_ARM_REG_R7, writer),
                         (UC_ARM_REG_R8, 256), (UC_ARM_REG_R9, 256), (UC_ARM_REG_R11, source)):
        cpu.reg_write(which, value)
    calls = []
    terminal = {}

    def hook(_cpu, address, _size, _user_data):
        if address in PROGRESS_CALLS:
            # Bypass progress formatting/notification. Preserve the storage loop
            # and its update to the input cursor and written-byte count.
            cpu.reg_write(UC_ARM_REG_R0, 0)
            cpu.reg_write(UC_ARM_REG_R1, 0)
            cpu.reg_write(UC_ARM_REG_PC, address + 4)
        elif address == 0x38724:  # WriteFile
            if len(calls) == len(responses):
                terminal.update(branch='reentered WriteFile', remainder=reg(UC_ARM_REG_R8))
                cpu.emu_stop()
                return
            success, written = responses[len(calls)]
            requested = reg(UC_ARM_REG_R2)
            if not 0 <= written <= requested or reg(UC_ARM_REG_R0) != 0x41:
                raise ValueError('Unexpected native write arguments')
            calls.append({'requested': requested, 'cursor': reg(UC_ARM_REG_R1) - source,
                          'success': bool(success), 'written': written})
            put(reg(UC_ARM_REG_R3), written)
            result(success)
        elif address in (0x38714, 0x385e4, 0x386c4, 0x386e4):
            result(1)
        elif address == 0x384b4:  # GetLastError after a failed write
            result(29)
        elif address in (WRITE_ERROR_LOG, WRITE_LOOP_COMPLETE):
            terminal.update(branch='write-error' if address == WRITE_ERROR_LOG else 'loop-completed',
                            remainder=reg(UC_ARM_REG_R8))
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(WRITE_LOOP, 0x1c43c, count=600)
    if not terminal:
        raise RuntimeError(f'Native writer did not produce a result at {reg(UC_ARM_REG_PC):#x}')
    return dict(terminal, calls=calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('installer', type=Path)
    args = parser.parse_args()
    data = args.installer.read_bytes()
    if sha256(data).hexdigest() != INSTALLER_SHA:
        parser.error('Expected the exact .061 OEM installer')
    program = pefile.PE(data=data)
    scenarios = {
        'positive_short_write': native_write(program, ((1, 96), (1, 160))),
        'write_fault_after_partial_progress': native_write(program, ((1, 96), (0, 0))),
        'success_without_progress': native_write(program, ((1, 0),) * 4),
    }
    short, error, stalled = scenarios.values()
    assert [entry['requested'] for entry in short['calls']] == [256, 160]
    assert short['branch'] == 'loop-completed' and not short['remainder']
    assert error['branch'] == 'write-error' and error['remainder'] == 160
    assert stalled['branch'] == 'reentered WriteFile' and stalled['remainder'] == 256
    assert all(entry['cursor'] == 0 for entry in stalled['calls'])
    print(json.dumps(scenarios, indent=2))


if __name__ == '__main__':
    main()
