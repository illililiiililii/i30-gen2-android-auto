"""Exercise stock DMB's frame handoff with ARM call doubles and an isolated lease probe."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import pefile
from pyfatfs.PyFatFS import PyFatFS
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP,
)

from build_gd13my_diska import PARTITION_OFFSET
from verify_gd13my_accel import AccelProbe, EXIT_API, EXPERIMENTS, ROOT, build, rom_exports


DMB_SHA256 = 'ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f'
REQUEST = 0x00B11C90
SURFACE_DESC = 0x0079A848
SCRATCH = 0x02000000
SURFACE = SCRATCH + 0x100
VTABLE = SCRATCH + 0x200
LOCK = SCRATCH + 0x300
UNLOCK = SCRATCH + 0x304
PIXELS = SCRATCH + 0x1000
INPUT = SCRATCH + 0x2000
FRAME = SCRATCH + 0x5000
INPUT_BYTES = 137
ERROR_STATE = SCRATCH + 0x40
RECOVERY_QUEUE = SCRATCH + 0x44
E_FAIL = 0x80004005


def frame_case(pe, reply):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base = pe.OPTIONAL_HEADER.ImageBase
    image = pe.get_memory_mapped_image()
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, image)
    cpu.mem_map(SCRATCH, 0x6000)
    trace = []

    def word(addr):
        return struct.unpack('<I', cpu.mem_read(addr, 4))[0]

    def put(addr, value):
        cpu.mem_write(addr, struct.pack('<I', value))

    put(SURFACE, VTABLE)
    put(VTABLE + 0x4C, LOCK)
    put(VTABLE + 0x68, UNLOCK)
    put(0x00B12010, SURFACE)
    put(0x00272710, 6)
    put(FRAME - 0xF8, INPUT)
    put(FRAME - 0xF0, INPUT_BYTES)
    put(FRAME - 0x10C, ERROR_STATE)
    put(0x0010158C, RECOVERY_QUEUE)
    cpu.mem_write(0x000E7348, struct.pack('<B3xH', 61, 6))
    for reg, value in ((UC_ARM_REG_R5, SCRATCH + 0x10), (UC_ARM_REG_R7, SURFACE_DESC),
                       (UC_ARM_REG_FP, FRAME), (UC_ARM_REG_SP, FRAME - 0x200)):
        cpu.reg_write(reg, value)

    def hook(machine, address, size, _):
        r0, r1, r2, r3 = (machine.reg_read(reg) for reg in (
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
        ))
        if address == 0x469C0:
            assert (r0, r1, r2) == (SURFACE_DESC, 0, 0x6C)
            machine.mem_write(r0, bytes(r2))
        elif address == LOCK:
            assert (r0, r1, r2, r3) == (SURFACE, 0, SURFACE_DESC, 8)
            assert word(SURFACE_DESC) == 0x6C
            put(r2 + 0x10, 704)
            put(r2 + 0x20, PIXELS)
            trace.append('lock')
        elif address in (0x46230, 0x46220):
            trace.append('enter' if address == 0x46230 else 'leave')
        elif address == 0x46150:
            assert (r1, r2, r3) == (0x22080C, REQUEST, 556)
            assert [word(r2 + x) for x in (0x1C, 0x20, 0x28, 0x2C)] == [
                704, INPUT, INPUT_BYTES, PIXELS
            ]
            status = word(machine.reg_read(UC_ARM_REG_SP))
            if reply == E_FAIL:
                assert word(status) == E_FAIL
                trace.append('decode_transport_failure')
            else:
                put(status, reply)
                trace.append('decode_call_return')
            machine.reg_write(UC_ARM_REG_R0, int(reply != E_FAIL))
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
            return
        elif address == UNLOCK:
            assert (r0, r1) == (SURFACE, 0)
            trace.append('unlock')
        elif address == 0x46200:
            assert (r0, r2, r3) == (RECOVERY_QUEUE, 8, 0xFFFFFFFF)
            assert word(r1) & 0xFFFF == 0x8003
            assert word(ERROR_STATE) == 4
            trace.append('recovery_message')
        elif address in (0x460D0, 0x45FA0):
            pass
        elif address in (0x5BA48, 0x5C3E4):
            trace.append('normal_tail' if address == 0x5BA48 else 'error_tail')
            machine.emu_stop()
            return
        else:
            return
        machine.reg_write(UC_ARM_REG_R0, 0)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x5B8B8, 0, count=1000)
    if reply == E_FAIL:
        expected = ['lock', 'enter', 'decode_transport_failure', 'enter', 'leave', 'leave']
    else:
        expected = ['lock', 'enter', 'decode_call_return', 'leave']
    expected += (['enter', 'leave', 'recovery_message', 'error_tail'] if reply
                 else ['unlock', 'normal_tail'])
    assert trace == expected, trace
    return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--stock-disk', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New build directory')
    args = parser.parse_args()
    with PyFatFS(str(args.stock_disk), offset=PARTITION_OFFSET, read_only=True) as fs:
        dmb = fs.readbytes('/Application/Tdmb/GDDTDMB.exe')
    if hashlib.sha256(dmb).hexdigest() != DMB_SHA256:
        parser.error('Expected GD13MY .061 stock GDDTDMB.exe')
    pe = pefile.PE(data=dmb)
    report = {'scope': 'Unicorn ARM, mocked OS and display calls',
              'dmb_cases': {f'{status:#010x}': frame_case(pe, status)
                            for status in (0, 0x80004001, E_FAIL)}}
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / 'build') or output == ROOT / 'build':
        parser.error('--output must be below build/')
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=output) as work:
        target, _ = build(args.compiler.resolve(strict=True), Path(work), output, rom_exports(),
                          'i30-dsp-frame-lease-probe', EXIT_API,
                          tuple(EXPERIMENTS / name for name in (
                              'ce_dsp_frame_lease.c', 'ce_dsp_frame_lease_probe.c'
                          )), flags=('-Wall', '-Wextra', '-Werror'))
        report['lease_probe'] = AccelProbe(target).verify()
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
