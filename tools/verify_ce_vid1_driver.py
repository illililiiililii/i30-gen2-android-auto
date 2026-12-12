"""Check .061 VID1 command packing and decoder response semantics on isolated ARM."""

import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack

import pefile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

DRIVER_SHA256 = '8ea6bc31284d8225680ff0dad537e037df2126f7bdf05de490739c7771787ebf'
BASE, OBJ, REQUEST, STOP = 0x10000000, 0x20000000, 0x20001000, 0x20003000


def verify(driver):
    raw = driver.read_bytes()
    if sha256(raw).hexdigest() != DRIVER_SHA256:
        raise ValueError('Expected the unmodified .061 videodev.dll')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    image = pefile.PE(data=raw).get_memory_mapped_image()
    cpu.mem_map(BASE, (len(image) + 4095) & ~4095)
    cpu.mem_write(BASE, image)
    cpu.mem_map(OBJ, 0x4000)
    # Observe boundaries without executing external APIs, DSP resource
    # management or deallocation. Leave the mapped instructions unchanged.
    calls = []

    def stub(cpu, address, _size, _data):
        calls.append(address - BASE)
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for rva in (0xe084, 0xe0f4, 0x90ac, 0xe0d4, 0x976c, 0xe658):
        cpu.hook_add(UC_HOOK_CODE, stub, begin=BASE + rva, end=BASE + rva)

    def call(rva, r0, r1):
        cpu.reg_write(UC_ARM_REG_R0, r0)
        cpu.reg_write(UC_ARM_REG_R1, r1)
        cpu.reg_write(UC_ARM_REG_SP, STOP)
        cpu.reg_write(UC_ARM_REG_LR, STOP)
        cpu.emu_start(BASE + rva, STOP, count=256)
        assert cpu.reg_read(UC_ARM_REG_PC) == STOP
        return cpu.reg_read(UC_ARM_REG_R0)

    def read(address, fmt='I'):
        return unpack('<' + fmt, cpu.mem_read(address, 2 if fmt == 'H' else 4))[0]

    # Synthetic addresses are inert command fields. No stream driver or DSP runs.
    fields = {0: 6, 8: 800, 12: 480, 0x1c: 1600, 0x24: 0x103000, 0x28: 8152, 0x30: 0x280000,
              0x74: 3, 0x78: 0x75720000, 0x7c: 0x15050000, 0x80: 0x29020000}
    for offset, value in fields.items():
        cpu.mem_write(REQUEST + offset, pack('<I', value))
    assert call(0x999c, OBJ, REQUEST) == 0
    assert (read(OBJ + 12, 'H'), read(OBJ + 0xf8, 'H')) == (0x802, 0x803)
    assert [read(OBJ + i) for i in (0x14, 0x18, 0x1c)] == [3, 800, 480]
    assert read(OBJ + 0x122, 'H') == 3
    assert call(0x9af8, OBJ, REQUEST) == 0
    for dst, src in ((0xfc, 0x30), (0x104, 0x24), (0x108, 0x28), (0x124, 0x1c),
                     (0x12c, 0x78), (0x130, 0x7c), (0x134, 0x80)):
        assert read(OBJ + dst) == fields[src]
    print('H.264 commands 0802/0803, slot, geometry, PA, byte count, pitch and CSC fields matched')

    cpu.mem_write(OBJ + 0x14c, pack('<H', 1))
    cpu.mem_write(OBJ + 0x150, pack('<I', 7))
    for response, expected in ((0, 0), (0x65, 0), (0x76e, 1), (1, 0x8007000e),
                               (0x76d, 0x80004001), (4, 0x80070057), (0xffff, 0x80004005)):
        cpu.mem_write(OBJ + 0x13c, pack('<H', response))
        assert call(0x9b68, OBJ, REQUEST) == expected
        assert read(REQUEST + 4) == response
        assert read(REQUEST + 0x3c) == 1 and read(REQUEST + 0x38) == 7
        print(f'DSP {response:04x} -> VID {expected:08x}')

    # With PM absent, encoder cleanup ignores the nonzero decoder slot. A valid
    # encoder slot would require dereferencing the intentionally absent table.
    cpu.mem_write(OBJ, bytes(0x20))
    assert call(0xb6a8, REQUEST, OBJ) == 1
    cpu.mem_write(REQUEST + 0x74, pack('<I', 0))
    assert call(0xb2a4, REQUEST, OBJ) == 1
    print('Both zero-slot paths returned positive 1 without a release')

    # Run the decoder slot table operations with an isolated in-memory device.
    # The table update is observable. These stubs cannot prove DMA completion.
    device, table = OBJ + 0x2000, OBJ + 0x2100
    decoder_entry, encoder_entry = table + 0x4c + 8, table + 0x10c + 8
    cpu.mem_write(BASE + 0xf0c0, pack('<I', table))
    cpu.mem_write(device + 4, pack('<I', table))
    cpu.mem_write(decoder_entry, pack('<I', OBJ))
    cpu.mem_write(encoder_entry, pack('<I', 0xabcd))
    cpu.mem_write(REQUEST + 0x74, pack('<I', 3))
    calls.clear()
    assert call(0xb2a4, REQUEST, device) == 0
    assert calls == [0xe0f4, 0x90ac, 0xe0d4, 0x976c, 0xe658]
    assert not read(decoder_entry) and read(encoder_entry) == 0xabcd
    calls.clear()
    assert call(0xb2a4, REQUEST, device) == 1 and not calls
    print('Decoder slot 3 cleared once. Separate table intact. Repeat returned positive 1')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run ARM checks with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('driver', type=Path)
    verify(parser.parse_args().driver)
