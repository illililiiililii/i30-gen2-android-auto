"""Optional GD13MY INC tuner model with one synthetic T-DMB ensemble."""

from binascii import crc_hqx
from collections import Counter


def fib(*groups):
    data = b''.join(bytes(((kind << 5) | len(body),)) + body for kind, body in groups)
    if len(data) > 30:
        raise ValueError('DAB FIG groups exceed one Fast Information Block')
    data = (data + b'\xff').ljust(30, b'\0')[:30]
    return data + (crc_hqx(data, 0xffff) ^ 0xffff).to_bytes(2, 'big')


def test_ensemble():
    ensemble_id = b'\xe1\x0d'
    service_id = b'\xe1\x0d\x00\x01'
    subchannel = 3
    basic = fib(
        (0, b'\x00' + ensemble_id + b'\x00\x00'),  # Ensemble ID and CIF count.
        (0, bytes((1, subchannel << 2, 0, 0x88, 192))),  # EEP 3-A, 256 kbit/s.
        (0, b'\x28' + service_id + bytes((0, subchannel))),  # Bind the service component to its subchannel.
        (0, b'\x22' + service_id + bytes((1, 0x58, (subchannel << 2) | 2))),
    )
    ensemble = fib((1, b'\x00' + ensemble_id + b'GD13MY PC'.ljust(16) + b'\xff\x00'))
    programme = fib((1, b'\x05' + service_id + b'PC COUNTDOWN'.ljust(16) + b'\xff\xf0'))
    return basic + ensemble + programme + fib() * 9


class IncDmbTuner:
    """Stateful register and FIC simulation. PHY lock only exists for the test channel."""

    FREQUENCY_KHZ = 181280
    # .061 dmb.dll maps this frequency to RF row 3 at 0x1000d580. These
    # five synthesizer bytes distinguish the row from other scanned channels.
    RF_TUNING = slice(0xe1f, 0xe24)
    RF_TEST_CHANNEL = b'\x03\x00\x15\x4e\x4d'
    FIC_BASE = 0x1000
    TS_PACKET = 188
    NULL_PACKET = b'\x47\x1f\xff\x10' + b'\xff' * 184
    SERVICE_BITS_PER_SECOND = 256_000

    def __init__(self, *, primary=True, transport=b''):
        if transport and (len(transport) % self.TS_PACKET or
                          any(byte != 0x47 for byte in transport[::self.TS_PACKET])):
            raise ValueError('The DMB source requires aligned 188-byte MPEG-TS packets')
        self.primary = primary
        self.transport = transport
        self.transport_position = 0
        self.transport_bytes = 0
        self.transport_start = None
        self.next_transport_tick = 0
        self.present = True
        self.ensemble = test_ensemble()
        self.registers = {}
        self.ticks = 0
        self.timer_hz = 32768
        self.last_accesses = Counter()
        self.fic_reads = 0
        self.lock_requests = 0
        self.acquisition_start = None
        self.stop_started = None

    @property
    def locked(self):
        return (self.present and self.acquisition_start is not None and
                self.ticks - self.acquisition_start >= self.timer_hz // 10)

    @property
    def streaming(self):
        return self.locked and self.transport_start == self.acquisition_start and self.transport_position > 0

    def configure(self, present):
        if self.present != present:
            self.present = present
            self.registers.clear()
            self.acquisition_start = None
            self.stop_started = None

    def service(self, ticks, hz):
        self.ticks, self.timer_hz = ticks, hz

    def capture(self, length):
        if not self.transport or not self.locked or length <= 0 or length % self.TS_PACKET:
            return None
        if self.transport_start != self.acquisition_start:
            self.transport_start = self.acquisition_start
            self.transport_position = 0
            self.next_transport_tick = self.ticks
        if self.ticks < self.next_transport_tick:
            return None
        ticks = (length * 8 * self.timer_hz + self.SERVICE_BITS_PER_SECOND - 1) // self.SERVICE_BITS_PER_SECOND
        self.next_transport_tick = self.ticks + ticks
        start = self.transport_position
        source = self.transport[start:start + length]
        self.transport_position += len(source)
        self.transport_bytes += len(source)
        return source + self.NULL_PACKET * ((length - len(source)) // self.TS_PACKET)

    def read_word(self, register):
        if register == 0xe56:
            return 0x0000  # Present RF500 register. 0xffff means absent to .061.
        if register == 0x510:
            return 0x0c00 | (0x5000 if self.locked else 0)
        if register == 0x53b and self.stop_started is not None:
            return 0x8000 if self.ticks - self.stop_started >= max(1, self.timer_hz // 1000) else 0x4000
        if register == 0x209:
            return int(0x200 in self.registers)  # PLL status after configuration.
        if register == 0x700:
            return (self.registers.get(register, 0) & ~0x4000) | (0x4000 if self.locked else 0)
        if register in (0x707, 0x708):
            # A decode interval with low noise and one counter window on the calibrated test channel.
            return int(self.locked)
        if register == 0x709:
            return len(self.ensemble) - 1 if self.locked else 0
        if register == 0xb03:
            return 0 if self.locked else 0x100  # Uncorrectable RS blocks when the fixture is out of tune.
        return self.registers.get(register, 0)

    def read(self, byte_address):
        fic_offset = byte_address - self.FIC_BASE * 2
        if self.locked and 0 <= fic_offset < len(self.ensemble):
            self.fic_reads += 1
            return self.ensemble[fic_offset]
        register, suffix = divmod(byte_address, 2)
        self.last_accesses['read'] += 1
        return (self.read_word(register) >> (0 if suffix else 8)) & 255

    def write(self, byte_address, data):
        register, suffix = divmod(byte_address, 2)
        self.last_accesses['write'] += 1
        previous = self.registers.get(register, 0)
        if not suffix:
            self.registers[register] = (data << 8) | (previous & 255)
            return
        value = (previous & 0xff00) | data
        self.registers[register] = value
        if register == 0x53b and value & 0x4000:
            self.acquisition_start = None
            self.stop_started = self.ticks
        elif register == 0x53a and value & 1:
            self.lock_requests += 1
            tuning = bytes(self.registers.get(address, 0) & 255 for address in
                           range(self.RF_TUNING.start, self.RF_TUNING.stop))
            self.acquisition_start = self.ticks if self.primary and tuning == self.RF_TEST_CHANNEL else None

    def status(self):
        return {'present': self.present, 'phy_locked': self.locked,
                'frequency_khz': self.FREQUENCY_KHZ if self.locked else None,
                'streaming': self.streaming,
                'lock_requests': self.lock_requests, 'fic_bytes': self.fic_reads,
                'transport_bytes': self.transport_bytes,
                'register_bytes': dict(self.last_accesses)}
