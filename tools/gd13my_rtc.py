"""The BCD calendar registers used by the .061 EPS driver on I2C2."""

from datetime import datetime, timezone
from time import time


class EpsonRtc:
    # .061 EPS_IOControl reads six components individually, skipping weekday.
    CLOCK = (0, 1, 2, 4, 5, 6)

    def __init__(self, now=time, offset=0):
        self.now = now
        self.offset = offset
        self.registers = bytearray(16)
        self.pending = {}
        self.snapshot = None
        self.snapshot_until = 0
        self.read_count = self.write_count = 0

    def fields(self, now):
        current = datetime.fromtimestamp(now + self.offset, timezone.utc)
        return (current.second, current.minute, current.hour, (current.weekday() + 1) % 7,
                current.day, current.month, current.year % 100)

    def bcd(self, index, values):
        tens, ones = divmod(values[index], 10)
        return self.pending.get(index, tens << 4 | ones)

    def read(self, register):
        self.read_count += 1
        index = register & 15
        if index >= 7:
            return self.registers[index]
        now = self.now()
        if index == 6:
            self.snapshot = self.fields(now)
            self.snapshot_until = now + 1
        values = self.snapshot if self.snapshot is not None and now < self.snapshot_until else self.fields(now)
        if index == 0:
            self.snapshot = None
        return self.bcd(index, values)

    def write(self, register, value):
        self.write_count += 1
        index = register & 15
        if index not in self.CLOCK:
            self.registers[index] = value
            return
        self.pending[index] = value
        if index != 0:
            return  # The .061 driver writes decreasing registers, with seconds last.
        now = self.now()
        values = self.fields(now)
        fields = [self.bcd(register, values) for register in self.CLOCK]
        self.pending.clear()
        self.snapshot = None
        if any((value & 15) > 9 or value >> 4 > 9 for value in fields):
            return
        second, minute, hour, day, month, year = (10 * (value >> 4) + (value & 15) for value in fields)
        try:
            selected = datetime(2000 + year, month, day, hour, minute, second, tzinfo=timezone.utc)
        except ValueError:
            return
        self.offset = round(selected.timestamp() - now)
