"""Run the .061 INC scan routine with Windows CE I2C and clock call doubles."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

import pefile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

from gd13my_dmb_tuner import IncDmbTuner
from gd13my_mmio import I2cBus


DRIVER_SHA256 = 'a345ed135dd7d8b61ccb2e4b0e8d790815ec1ed1e992ad00d2be57bd35d47f96'
SCAN_CHANNEL = 0x10005c30
READ_REGISTER = 0x10005948
SCRATCH = 0x02000000
RETURN = SCRATCH + 0x1000
ARGUMENTS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


class StockScan:
    def __init__(self, filename):
        data = filename.read_bytes()
        if sha256(data).hexdigest() != DRIVER_SHA256:
            raise ValueError('Expected the extracted GD13MY .061 dmb.dll')
        pe = pefile.PE(data=data)
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(pe.OPTIONAL_HEADER.ImageBase, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
        self.cpu.mem_write(pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image())
        self.cpu.mem_map(SCRATCH, 0x10000)
        self.cpu.mem_write(0x10010b20, struct.pack('<I', 1))  # Non-null WinCE I2C context.
        self.cpu.mem_write(0x10010b38, struct.pack('<I', 1))  # The normal scan worker owns the scan flag.
        self.tuner = IncDmbTuner()
        self.bus = I2cBus({0x40: self.tuner}, address_bytes=2, register_bytes=2, max_transfer=4096)
        self.elapsed_ms = 0
        self.calls = {0x1000bf90: self.set_address, 0x1000bf80: self.noop, 0x1000bf70: self.noop,
                      0x1000bf60: self.i2c_read, 0x1000bfa0: self.i2c_write, 0x1000c0a0: self.sleep,
                      0x1000c0c0: self.clock, 0x1000c090: self.noop, 0x1000c734: self.memset,
                      0x1000c724: self.memcpy, 0x1000c784: self.divide,
                      0x1000c774: self.to_double, 0x1000c754: self.divide_double}
        self.cpu.hook_add(UC_HOOK_CODE, self.call_os)

    def call_os(self, cpu, address, _size, _data):
        handler = self.calls.get(address)
        if handler is not None:
            result = handler(*(cpu.reg_read(reg) for reg in ARGUMENTS))
            if isinstance(result, tuple):
                cpu.reg_write(UC_ARM_REG_R0, result[0])
                cpu.reg_write(UC_ARM_REG_R1, result[1])
            else:
                cpu.reg_write(UC_ARM_REG_R0, result)
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def call(self, entry, *arguments):
        for register, value in zip(ARGUMENTS, arguments):
            self.cpu.reg_write(register, value)
        self.cpu.reg_write(UC_ARM_REG_SP, SCRATCH + 0x8000)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN)
        self.cpu.emu_start(entry, RETURN, count=2000000)
        if self.cpu.reg_read(UC_ARM_REG_PC) != RETURN:
            raise RuntimeError('The stock scan exceeded its ARM instruction budget')
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def write_bus(self, data, *, stop):
        bus = self.bus
        bus.write(bus.COUNT, 2, len(data))
        bus.write(bus.CONTROL, 2, 0x8603 if stop else 0x8601)
        for byte in data:
            bus.write(bus.DATA, 1, byte)
        status = bus.read(bus.STAT, 2)
        return status & (bus.READY | 2) == bus.READY

    def set_address(self, _handle, address, *_args):
        self.bus.write(self.bus.ADDRESS, 2, address)
        return 0

    def i2c_read(self, _handle, address_wire, output, size):
        if not self.write_bus(address_wire.to_bytes(2, 'little'), stop=False):
            return 0
        bus = self.bus
        bus.write(bus.COUNT, 2, size)
        bus.write(bus.CONTROL, 2, 0x8403)
        if not bus.read(bus.STAT, 2) & bus.RX:
            return 0
        self.cpu.mem_write(output, bytes(bus.read(bus.DATA, 1) for _ in range(size)))
        return size

    def i2c_write(self, _handle, address_wire, data, size):
        payload = address_wire.to_bytes(2, 'little') + self.cpu.mem_read(data, size)
        return size if self.write_bus(payload, stop=True) else 0

    def sleep(self, milliseconds, *_args):
        self.elapsed_ms += milliseconds
        self.tuner.service(self.elapsed_ms, 1000)
        return 0

    def clock(self, *_args):
        return self.elapsed_ms

    def memset(self, destination, value, size, _reserved):
        self.cpu.mem_write(destination, bytes((value & 255,)) * size)
        return destination

    def memcpy(self, destination, source, size, _reserved):
        self.cpu.mem_write(destination, bytes(self.cpu.mem_read(source, size)))
        return destination

    @staticmethod
    def noop(*_args):
        return 0

    @staticmethod
    def divide(divisor, dividend, *_args):
        return dividend // divisor

    @staticmethod
    def to_double(number, *_args):
        return struct.unpack('<2I', struct.pack('<d', float(number)))

    @staticmethod
    def divide_double(a_low, a_high, b_low, b_high):
        numerator, denominator = struct.unpack('<2d', struct.pack('<4I', a_low, a_high, b_low, b_high))
        return struct.unpack('<2I', struct.pack('<d', numerator / denominator))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('driver', type=Path, help='Extracted and uncompressed .061 dmb.dll from the WinCE ROM')
    args = parser.parse_args()
    scan = StockScan(args.driver)
    absent = scan.call(SCAN_CHANNEL, 0x40, 183008)
    found = scan.call(SCAN_CHANNEL, 0x40, IncDmbTuner.FREQUENCY_KHZ)
    video_table = scan.cpu.mem_read(0x100137b8, 72)
    locked_snr = scan.call(0x10009ebc, 0x40)
    scan.call(0x10009cd0, 0x40)
    locked_vber_score = scan.call(0x10009c4c, 0x40)
    scan.tuner.configure(False)
    disconnected_id = scan.call(READ_REGISTER, 0x40, 0xe56)
    count = struct.unpack_from('<H', video_table, 6)[0]
    station_found = count == 1 and b'PC COUNTDOWN' in video_table and b'GD13MY PC' in video_table
    if (absent, found, disconnected_id, scan.tuner.fic_reads, station_found) != (0, 1, 0xffff, 384, True):
        raise RuntimeError(f'Unexpected stock scan results: {absent}, {found}, {disconnected_id:#x}, '
                           f'{scan.tuner.fic_reads} FIC bytes, {count} videos, table {video_table.hex()}')
    if (locked_snr, locked_vber_score) != (20, 100):
        raise RuntimeError(f'Stock DMB playback quality gate received {locked_snr}, {locked_vber_score}')
    print(json.dumps({'stock_scan_entry': hex(SCAN_CHANNEL), 'test_frequency_khz': IncDmbTuner.FREQUENCY_KHZ,
                      'negative_frequency_khz': 183008, 'station': 'PC COUNTDOWN', 'ensemble': 'GD13MY PC',
                      'fic_bytes': scan.tuner.fic_reads, 'duration_model_ms': scan.elapsed_ms,
                      'stock_snr': locked_snr, 'stock_vber_score': locked_vber_score,
                      'disconnected_register': hex(disconnected_id)}, indent=2))


if __name__ == '__main__':
    main()
