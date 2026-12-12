"""Compare the actual ARM kernels in two linked GD13MY CE projection DLLs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
from struct import pack

import pefile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import (UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A8)


class Kernel:
    source, output, stack, stop = 0x100010, 0x200010, 0x4ff000, 0x4ff800

    def __init__(self, build):
        blob = (build / 'i30usb.dll').read_bytes()
        pe = pefile.PE(data=blob)
        self.digest = sha256(blob).hexdigest()
        manifest = json.loads((build / 'abi.json').read_bytes())['i30usb.dll']
        if manifest['sha256'] != self.digest:
            raise ValueError(f'{build} ABI metadata does not match the projection DLL')
        self.functions = manifest['video_function_rvas']
        self.base = pe.OPTIONAL_HEADER.ImageBase
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A8)
        self.cpu.mem_map(self.base, pe.OPTIONAL_HEADER.SizeOfImage)
        self.cpu.mem_write(self.base, pe.get_memory_mapped_image())
        self.cpu.mem_map(0x100000, 0x400000)
        self.cpu.reg_write(UC_ARM_REG_C1_C0_2, 0x00f00000)
        self.cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.cpu.hook_add(UC_HOOK_BLOCK, self.count)

    def count(self, cpu, address, size, user):
        # Both kernels and their local callees are compiled with -marm.
        self.instructions += size // 4

    def run(self, name, data, length, args):
        cpu = self.cpu
        guard = b'guard!'
        cpu.mem_write(self.source, data)
        cpu.mem_write(self.output - len(guard), guard + bytes([0xa5]) * length + guard)
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            cpu.reg_write(reg, value)
        cpu.mem_write(self.stack, pack('<' + 'I' * len(args[4:]), *args[4:]))
        cpu.reg_write(UC_ARM_REG_LR, self.stop)
        cpu.reg_write(UC_ARM_REG_SP, self.stack)
        self.instructions = 0
        cpu.emu_start(self.base + self.functions[name], self.stop, timeout=20_000_000)
        assert cpu.reg_read(UC_ARM_REG_PC) == self.stop
        assert cpu.mem_read(self.output - len(guard), len(guard)) == guard
        assert cpu.mem_read(self.output + length, len(guard)) == guard
        assert cpu.mem_read(self.source, len(data)) == data
        return cpu.mem_read(self.output, length), self.instructions


def compare(scalar, neon, *, bgra_only=False):
    rng = random.Random(0xa8)
    frames = []
    for w, h in ((8, 2), (24, 6), (320, 240), (800, 480)):
        data = rng.randbytes(w * h * 3 // 2)
        args = (w, h, Kernel.source, Kernel.output)
        golden, before = scalar.run('h264bsdConvertToBGRA', data, w * h * 4, args)
        actual, after = neon.run('i30_yuv420_bgra_neon', data, w * h * 4, args)
        assert actual == golden and actual[3::4] == bytes([255]) * (w * h)
        frames.append(dict(width=w, height=h, sha256=sha256(actual).hexdigest(),
                           scalar_instructions=before, neon_instructions=after))
    if bgra_only:
        return dict(scalar_dll=scalar.digest, neon_dll=neon.digest, bgra_frames=frames, chroma_cases=0)
    cases = 0
    for rows, stride in ((2, 11), (4, 24), (8, 400)):
        plane = stride * (rows + 1)
        data = rng.randbytes(2 * plane)
        for fx in range(8):
            for fy in range(8):
                expected = bytearray([0xa5]) * 128
                for p in range(2):
                    for y in range(rows):
                        for x in range(8):
                            i = p * plane + y * stride + x
                            top = data[i] * (8 - fx) + data[i + 1] * fx
                            bottom = data[i + stride] * (8 - fx) + data[i + stride + 1] * fx
                            expected[p * 64 + y * 8 + x] = (top * (8 - fy) + bottom * fy + 32) >> 6
                actual, _ = neon.run('i30_h264_chroma8_neon', data, 128,
                                     (Kernel.source, Kernel.output, stride, plane, rows, fx, fy))
                assert actual == expected
                cases += 1
    return dict(scalar_dll=scalar.digest, neon_dll=neon.digest, bgra_frames=frames, chroma_cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scalar', type=Path)
    parser.add_argument('neon', type=Path)
    parser.add_argument('--bgra-only', action='store_true', help='Skip experimental H.264 chroma kernels')
    args = parser.parse_args()
    print(json.dumps(compare(Kernel(args.scalar), Kernel(args.neon), bgra_only=args.bgra_only), indent=2))
