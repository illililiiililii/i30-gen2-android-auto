"""Virtual ADV7180 input and OMAP ISP/CCDC capture for the .061 camera driver."""

from time import monotonic

from gd13my_mmio import ResetBank


class Adv7180:
    STATUS = {0x10: 0x0d, 0x11: 0x1c, 0x12: 0, 0x13: 0x69}

    def __init__(self):
        self.registers = bytearray(256)
        self.signal = True
        self.reads = self.writes = 0

    @property
    def locked(self):
        return self.signal and self.registers[0x0f] & 0x24 != 0x24

    def read(self, register):
        self.reads += 1
        if register == 0x10 and not self.locked:
            return 0  # No valid video and no lock.
        if register == 0x13 and not self.locked:
            return 0
        return self.STATUS.get(register, self.registers[register])

    def write(self, register, value):
        self.writes += 1
        if register == 0x0f and value & 0x80:
            self.registers[:] = bytes(len(self.registers))
        elif register not in self.STATUS:
            self.registers[register] = value


class CameraIsp(ResetBank):
    """Write numbered UYVY frames to the active guest capture buffer."""

    IRQ_ENABLE, IRQ_STATUS, CTRL = 0x0c, 0x10, 0x40
    PCR, SYN_MODE, HORZ_INFO, VERT_LINES, STRIDE, FIELD_OFFSET, ADDRESS = (
        0x604, 0x608, 0x614, 0x61c, 0x624, 0x628, 0x62c)
    CAPTURE_ON, CAPTURE_WRITE, CCDC_CLOCK = 1, 1 << 17, 1 << 8
    FRAME_IRQ, ERROR_IRQ = 1 << 8, 1 << 11
    WIDTH = 720

    def __init__(self, now=monotonic):
        super().__init__(reset=0x04, status=0x08)
        self.decoder = Adv7180()
        self.now = now
        self.started = None
        self.last_index = -1
        self.frames = self.skipped = self.rejected = self.completed_irqs = 0
        self.last_dma = None

    def write(self, offset, size, value):
        if offset == self.IRQ_STATUS and size == 4:
            pending = self.read(offset, size)
            if pending & value & self.FRAME_IRQ:
                self.completed_irqs += 1
            value = pending & ~value
        super().write(offset, size, value)

    def irq_pending(self):
        return bool(self.read(self.IRQ_STATUS, 4) & self.read(self.IRQ_ENABLE, 4))

    def service(self, contains_ram, write_ram):
        if (not self.decoder.locked or not self.read(self.PCR, 4) & self.CAPTURE_ON
                or not self.read(self.SYN_MODE, 4) & self.CAPTURE_WRITE
                or not self.read(self.CTRL, 4) & self.CCDC_CLOCK):
            self.started = None
            self.last_index = -1
            return
        from gd13my_countdown import DURATION, FPS, countdown_luma

        now = self.now()
        if self.started is None:
            self.started = now
        index = int((now - self.started) * FPS)
        if index <= self.last_index:
            return
        self.skipped += max(0, index - self.last_index - 1)
        self.last_index = index
        width = self.WIDTH
        clocks = (self.read(self.HORZ_INFO, 4) & 0x7fff) + 1
        field_lines = (self.read(self.VERT_LINES, 4) & 0x7fff) + 1
        field_offset = self.read(self.FIELD_OFFSET, 4) & 0xfff
        # In the stock interlaced layout each field advances two SDRAM lines.
        height = field_lines * 2 if field_offset == 0x249 else field_lines
        pitch = self.read(self.STRIDE, 4) & 0xffff
        address = self.read(self.ADDRESS, 4)
        self.last_dma = {'address': hex(address), 'clocks': clocks, 'height': height, 'pitch': pitch,
                         'field_lines': field_lines, 'field_offset': hex(field_offset)}
        if (clocks not in (width, width * 2) or field_offset not in (0, 0x249)
                or not 240 <= height <= 576 or not width * 2 <= pitch <= 4096
                or not address or address & 31 or not contains_ram(address, pitch * (height - 1) + width * 2)):
            self.rejected += 1
            super().write(self.IRQ_STATUS, 4, self.read(self.IRQ_STATUS, 4) | self.ERROR_IRQ)
            return
        luma = countdown_luma(index % (DURATION * FPS), width, height)
        pixels = bytearray(len(luma) * 2)
        pixels[::2] = b'\x80' * len(luma)
        pixels[1::2] = luma
        if pitch == width * 2:
            write_ram(address, bytes(pixels))
        else:
            for row in range(height):
                offset = row * width * 2
                write_ram(address + row * pitch, bytes(pixels[offset:offset + width * 2]))
        self.frames += 1
        super().write(self.IRQ_STATUS, 4, self.read(self.IRQ_STATUS, 4) | self.FRAME_IRQ)

    def report(self):
        return {'decoder_reads': self.decoder.reads, 'decoder_writes': self.decoder.writes,
                'frames_written': self.frames, 'skipped_source_frames': self.skipped,
                'rejected_dma': self.rejected, 'acknowledged_frame_irqs': self.completed_irqs,
                'last_capture': self.last_dma}
