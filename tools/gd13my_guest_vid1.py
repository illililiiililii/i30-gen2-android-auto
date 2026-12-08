"""Optional emulator endpoint at the .061 VID1 stream driver's H.264 calls."""

from collections import Counter
from ctypes import c_char_p
import struct

from unicorn import UC_HOOK_CODE, UcError
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)
from unicorn.unicorn_py3.unicorn import uclib

from gd13my_arm import cp15, translate
from gd13my_vid1 import HostVid1Decoder, MAX_ACCESS_UNIT, Vid1Layout


INIT, DECODE, CLEANUP = 0x220808, 0x22080c, 0x220810
VID1_REQUEST = struct.Struct('<139I')
WORD = struct.Struct('<I')
PAGE = 4096
IOCONTROL = bytes.fromhex('f0432de90380a0e10250a0e10170a0e10090b0e10060a0e35301000a004099e5')
CLOSE = bytes.fromhex('70402de90040b0e10000a0e31a00000a002094e568309fe5030052e11600001a')
CLOSE_DELTA = 0xa42c - 0x9cd0
HANDLE_TAG = b'Idiv'


class GuestRam:
    """Preflight a guest virtual span before changing any bytes."""

    def __init__(self, run, address, size, *, writable=False):
        if not address or not 0 < size <= 2 * 1024 * 1024 or address + size > 1 << 32:
            raise ValueError('Invalid VID1 guest span')
        self.cpu = run.cpu
        self.offset = address % PAGE
        self.size = size
        self.pages = []
        for offset in range(0, self.offset + size, PAGE):
            page = address - self.offset + offset
            mapped = translate(self.cpu, page)
            if mapped is None or mapped.physical is None or not run.contains_ram(mapped.physical, PAGE):
                raise ValueError('Unmapped VID1 guest span')
            if writable:
                if mapped.l2 is not None:
                    access = (mapped.l2 >> 4) & 3 | (mapped.l2 >> 7) & 4
                else:
                    access = (mapped.l1 >> 10) & 3 | (mapped.l1 >> 13) & 4
                if access == 0 or access & 4:
                    raise ValueError('Read-only VID1 guest span')
            self.pages.append(mapped.physical)
        self.contiguous = all(value == self.pages[0] + index * PAGE for index, value in enumerate(self.pages))

    def fragments(self, start, size):
        if not 0 <= start <= start + size <= self.size:
            raise ValueError('VID1 transfer exceeds its guest span')
        position = start + self.offset
        if self.contiguous:
            yield self.pages[0] + position, size
            return
        while size:
            index, offset = divmod(position, PAGE)
            count = min(PAGE - offset, size)
            yield self.pages[index] + offset, count
            position += count
            size -= count

    def read(self):
        return b''.join(self.cpu.mem_read(at, size) for at, size in self.fragments(0, self.size))

    def write(self, offset, data):
        position = 0
        for address, count in self.fragments(offset, len(data)):
            self.cpu.mem_write(address, bytes(data[position:position + count]))
            position += count

    def write_plane(self, plane, layout):
        """Copy the live PyAV plane into guest RAM without allocating Python bytes."""
        row_bytes = layout.row_bytes
        stride, pointer = plane.line_size, plane.buffer_ptr
        required = (layout.height - 1) * stride + row_bytes
        if not pointer or stride < row_bytes or required > plane.buffer_size:
            raise ValueError('Invalid host VID1 pixel plane')
        if stride == row_bytes == layout.pitch:
            rows = ((0, 0, layout.span_bytes),)
        else:
            rows = ((row * layout.pitch, row * stride, row_bytes) for row in range(layout.height))
        write = uclib.uc_mem_write
        for target, source, length in rows:
            for address, count in self.fragments(target, length):
                status = write(self.cpu._uch, address, c_char_p(pointer + source), count)
                if status:
                    raise UcError(status, address, count)
                source += count

    def overlaps(self, other):
        return any(a < b + b_size and b < a + a_size for a, a_size in self.fragments(0, self.size)
                   for b, b_size in other.fragments(0, other.size))


def executable_aliases(run, physical):
    """Find current short-descriptor executable mappings of the driver page."""
    cpu = run.cpu
    if not cp15(cpu, 1) & 1:
        return
    control = cp15(cpu, 2, 2)
    if control & (1 << 31):
        return
    split = control & 7
    switch = 4096 >> split
    tables = [(0, switch, cp15(cpu, 2) & ~((1 << (14 - split)) - 1))] if not control & 0x10 else []
    if split and not control & 0x20:
        tables.append((switch, 4096, cp15(cpu, 2, 1) & ~0x3fff))
    for first, last, table in tables:
        l1_address = table + first * 4
        if not run.contains_ram(l1_address, (last - first) * 4):
            continue
        for index, (item,) in enumerate(
                struct.iter_unpack('<I', cpu.mem_read(l1_address, (last - first) * 4)), first):
            va = index << 20
            if item & 3 == 2 and not item & ((1 << 18) | 16) and item & 0xfff00000 == physical & 0xfff00000:
                yield va | (physical & 0xfffff)
            elif item & 3 == 1:
                page_table = item & 0xfffffc00
                if not run.contains_ram(page_table, 1024):
                    continue
                for page, (entry,) in enumerate(struct.iter_unpack('<I', cpu.mem_read(page_table, 1024))):
                    if entry & 3 == 2 and entry & 0xfffff000 == physical & 0xfffff000:
                        yield va | (page << 12) | (physical & (PAGE - 1))


class GuestVid1:
    """Track genuine VID open contexts and complete supported H.264 IOCTLs inline."""

    def __init__(self, run, av, backend):
        self.run, self.av, self.backend = run, av, backend
        self.slots = {}
        self.counts = Counter()
        self.errors = Counter()
        self.last_failure = None
        self.decode_seconds = self.copy_seconds = 0.0
        self.hooks = []
        self.physical = None
        self.close_physical = None
        self.address = None
        self.scans = 0

    def discover(self):
        if self.hooks or self.scans >= 3:
            return
        self.scans += 1
        cpu = self.run.cpu
        for base, length in self.run.ram:
            for offset in range(0, length, 1024 * 1024):
                data = cpu.mem_read(base + offset, min(1024 * 1024 + len(IOCONTROL), length - offset))
                at = data.find(IOCONTROL)
                while at >= 0:
                    physical = base + offset + at
                    for address in executable_aliases(self.run, physical):
                        close = translate(cpu, address + CLOSE_DELTA)
                        if (close and close.physical is not None and
                                self.run.contains_ram(close.physical, len(CLOSE)) and
                                cpu.mem_read(close.physical, len(CLOSE)) == CLOSE):
                            self.bind(cpu, address, physical, close.physical)
                            return
                    at = data.find(IOCONTROL, at + 1)

    def bind(self, cpu, address, physical, close_physical):
        self.physical, self.address = physical, address
        self.close_physical = close_physical
        close = address + CLOSE_DELTA
        self.hooks.append(cpu.hook_add(UC_HOOK_CODE, self.ioctl, begin=address, end=address))
        self.hooks.append(cpu.hook_add(UC_HOOK_CODE, self.closed, begin=close, end=close))
        cpu.ctl_flush_tb()

    def physical_matches(self, cpu, address, physical, signature):
        mapping = translate(cpu, address)
        return mapping and mapping.physical == physical and cpu.mem_read(physical, len(signature)) == signature

    def ioctl(self, cpu, address, _size, _data):
        command = cpu.reg_read(UC_ARM_REG_R1)
        if command not in (INIT, DECODE, CLEANUP) or not self.physical_matches(cpu, address, self.physical, IOCONTROL):
            return
        handle = cpu.reg_read(UC_ARM_REG_R0)
        acquired = any(ctx == handle for ctx, _ in self.slots)
        if command != INIT and not acquired:
            # A native decoder or a second cleanup of a released context still
            # belongs to the stock driver. Its arguments may already be gone.
            return
        key = None
        try:
            if GuestRam(self.run, handle, 4).read() != HANDLE_TAG or cpu.reg_read(UC_ARM_REG_R3) < VID1_REQUEST.size:
                return
            request = GuestRam(self.run, cpu.reg_read(UC_ARM_REG_R2), VID1_REQUEST.size,
                               writable=command != CLEANUP)
            row = VID1_REQUEST.unpack(request.read())
            if row[0] != 6 and not acquired:
                return
            key = handle, row[29]
            if command == CLEANUP:
                if key in self.slots:
                    self.release(key)
                    self.reply(cpu, True)
                return
            target, length = struct.unpack('<II', GuestRam(self.run, cpu.reg_read(UC_ARM_REG_SP), 8).read())
            if length < 4:
                raise ValueError('VID1 result field is too short')
            status = GuestRam(self.run, target, 4, writable=True)
            if status.overlaps(request):
                raise ValueError('VID1 result overlaps its request')
            if command == INIT:
                if acquired or len(self.slots) >= 2:
                    raise ValueError('VID1 already owns a slot')
                width, height = row[2:4]
                if row[5] < width or row[6] < height:
                    raise ValueError('VID1 surface is smaller than the decoder picture')
                layout = Vid1Layout(width, height, row[7])
                slot = next(index for index in range(1, 17) if all(index != number for _, number in self.slots))
                decoder = HostVid1Decoder(self.av, self.backend, layout)
                request.write(0x74, WORD.pack(slot))
                status.write(0, WORD.pack(0))
                self.slots[handle, slot] = decoder
                self.counts['initialized'] += 1
            else:
                decoder = self.slots.get(key)
                if decoder is None:
                    return
                if not 0 < row[10] <= MAX_ACCESS_UNIT or row[7] != decoder.layout.pitch:
                    raise ValueError('Invalid VID1 input length or changed pitch')
                source = GuestRam(self.run, row[8], row[10])
                surface = GuestRam(self.run, row[11], decoder.layout.span_bytes, writable=True)
                if source.overlaps(surface) or request.overlaps(surface) or status.overlaps(surface):
                    raise ValueError('VID1 buffers overlap the output surface')
                hardware_before = decoder.hardware_frames
                decode_before, copy_before = decoder.decode_seconds, decoder.copy_seconds
                consumed = decoder.decode(source.read(), surface.write, write_plane=surface.write_plane)
                request.write(4, WORD.pack(0x65))
                request.write(0x38, struct.pack('<II', consumed, 0))
                status.write(0, WORD.pack(0))
                self.counts['decoded'] += 1
                self.counts['pixels_written_bytes'] += decoder.layout.height * decoder.layout.row_bytes
                self.counts['hardware_frames'] += decoder.hardware_frames - hardware_before
                self.decode_seconds += decoder.decode_seconds - decode_before
                self.copy_seconds += decoder.copy_seconds - copy_before
            self.reply(cpu, True)
        except (OSError, RuntimeError, ValueError, UcError, self.av.FFmpegError) as error:
            self.errors[type(error).__name__] += 1
            self.last_failure = {'ioctl': hex(command), 'message': str(error)[:160]}
            if command == DECODE and key in self.slots:
                self.release(key)
            self.reply(cpu, False)

    @staticmethod
    def reply(cpu, success):
        cpu.reg_write(UC_ARM_REG_R0, int(success))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def closed(self, cpu, address, _size, _data):
        if self.physical_matches(cpu, address, self.close_physical, CLOSE):
            handle = cpu.reg_read(UC_ARM_REG_R0)
            for key in tuple(self.slots):
                if key[0] == handle:
                    self.release(key)

    def release(self, key):
        self.slots.pop(key).close()
        self.counts['released'] += 1

    def report(self):
        return {'backend': self.backend, 'driver_entry': hex(self.address) if self.address else None,
                'scans': self.scans, 'active_slots': len(self.slots), 'calls': dict(self.counts),
                'errors': dict(self.errors), 'last_failure': self.last_failure,
                'decode_seconds': round(self.decode_seconds, 6),
                'convert_and_copy_seconds': round(self.copy_seconds, 6)}

    def close(self):
        for key in tuple(self.slots):
            self.release(key)
