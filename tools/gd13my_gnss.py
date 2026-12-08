"""Generate a bounded NMEA receiver stream for GD13MY COM2."""

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import reduce
from math import asin, atan2, cos, degrees, isfinite, radians, sin
from operator import xor


@dataclass(frozen=True)
class GnssFix:
    latitude: float = 37.4700
    longitude: float = 127.0400
    speed: float = 0
    course: float = 0

    def __post_init__(self):
        values = self.latitude, self.longitude, self.speed, self.course
        if (not all(isfinite(value) for value in values) or not -90 <= self.latitude <= 90 or
                not -180 <= self.longitude <= 180 or not 0 <= self.speed <= 350 or not 0 <= self.course < 360):
            raise ValueError('Invalid virtual GPS position, speed or course')

    def advance(self, seconds):
        if not self.speed:
            return self
        distance = self.speed * seconds / (3600 * 6371.0)
        latitude, longitude, course = map(radians, (self.latitude, self.longitude, self.course))
        slope = sin(latitude) * cos(distance) + cos(latitude) * sin(distance) * cos(course)
        next_latitude = asin(max(-1.0, min(1.0, slope)))
        next_longitude = longitude + atan2(sin(course) * sin(distance) * cos(latitude),
                                            cos(distance) - sin(latitude) * sin(next_latitude))
        return GnssFix(degrees(next_latitude), (degrees(next_longitude) + 540) % 360 - 180,
                       self.speed, self.course)


def data_coordinate(value, width, positive, negative):
    whole, minute = divmod(round(abs(value) * 600000), 600000)
    return f'{whole:0{width}d}{minute / 10000:07.4f},{positive if value >= 0 else negative}'


def sentence(body):
    data = body.encode('ascii')
    return b'$' + data + f'*{reduce(xor, data):02X}\r\n'.encode('ascii')


def nmea(fix, stamp):
    latitude = data_coordinate(fix.latitude, 2, 'N', 'S')
    longitude = data_coordinate(fix.longitude, 3, 'E', 'W')
    time_field = stamp.strftime('%H%M%S.00')
    date = stamp.strftime('%d%m%y')
    return (sentence(f'GPRMC,{time_field},A,{latitude},{longitude},{fix.speed / 1.852:.2f},{fix.course:.2f},{date},,,A') +
            sentence(f'GPGGA,{time_field},{latitude},{longitude},1,08,0.9,0.0,M,0.0,M,,'))


class VirtualGnss:
    def __init__(self):
        self.fix = GnssFix()
        self.enabled = True
        self.last_tick = None
        self.transmitted = 0

    def update(self, uart, enabled, fix):
        uart.input.clear()
        self.fix, self.enabled = fix, enabled
        self.last_tick = None

    def service(self, uart, ticks, timer_hz):
        if not self.enabled or uart.input or not uart.data[4] & 1 or uart.data[0x0c] & 0x80:
            return
        if self.last_tick is not None:
            elapsed = (ticks - self.last_tick) / timer_hz
            if elapsed < 1:
                return
            self.fix = self.fix.advance(elapsed)
        self.last_tick = ticks
        uart.input.extend(nmea(self.fix, datetime.now(timezone.utc)))
        self.transmitted += 2


class VirtualGnb(VirtualGnss):
    """GN GPS receiver startup on the stock GPIO1 reset and COM2 UART."""

    RESET_PIN = 1 << 1
    # .061 DrFish decodes #STAT at 0x4b5ac. It needs a delimiter after the
    # decimal ROM version and the additive 8-bit checksum after ampersand.
    STARTUP = b'#STAT 0 506 &67\r\n'

    def __init__(self):
        super().__init__()
        self.uart = None
        self.state = 'waiting for reset'
        self.ready_at = None

    def connect_board(self, uart, gpio):
        self.uart = uart
        gpio.write(0x3c, 4, gpio.read(0x3c, 4) & ~self.RESET_PIN)
        gpio.output_changed = self.reset_output

    def update(self, uart, enabled, fix):
        self.fix = fix
        if self.enabled != enabled:
            self.enabled = enabled
            uart.input.clear()

    def reset_output(self, changed, value):
        if not changed & self.RESET_PIN:
            return
        # DrFish drives GPIO1 high during its reset delay, then clears it.
        if value & self.RESET_PIN:
            self.state = 'reset asserted'
            self.ready_at = None
            self.uart.input.clear()
        elif self.state == 'reset asserted':
            self.state = 'booting'

    def service(self, uart, ticks, timer_hz):
        if not self.enabled or self.state != 'booting':
            return
        if self.ready_at is None:
            self.ready_at = ticks + timer_hz * 120 // 1000
        if ticks >= self.ready_at and uart.data[4] & 1 and not uart.data[0x0c] & 0x80:
            uart.input.extend(self.STARTUP)
            self.transmitted += 1
            self.state = 'STAT sent'


class VehiclePulseInput:
    """Drive the .061 GPS1 speed and reverse inputs from the virtual drive controls."""

    SPEED_PIN = 1 << (57 % 32)
    REVERSE_PIN = 1 << (93 % 32)

    def __init__(self, pulses_per_km):
        if not 1 <= pulses_per_km <= 20000:
            raise ValueError('Invalid virtual speed-sensor calibration')
        self.pulses_per_km = pulses_per_km
        self.last_tick = None
        self.phase = 0.0
        self.emitted = self.missed = self.acknowledged = 0

    def connect_board(self, speed_gpio, reverse_gpio):
        self.speed_gpio, self.reverse_gpio = speed_gpio, reverse_gpio
        self.speed_gpio.acknowledged = self.speed_acknowledged

    def speed_acknowledged(self, pins):
        self.acknowledged += bool(pins & self.SPEED_PIN)

    def set_reverse(self, active):
        self.reverse_gpio.set_input(self.REVERSE_PIN, active)

    def service(self, ticks, hz, speed):
        previous, self.last_tick = self.last_tick, ticks
        if not speed:
            self.phase = 0.0
            return
        if previous is None or ticks <= previous:
            return
        self.phase += (ticks - previous) * speed * self.pulses_per_km / (hz * 3600)
        count = int(self.phase)
        if not count:
            return
        self.phase -= count
        if self.speed_gpio.read(0x18, 4) & self.SPEED_PIN:
            self.missed += count
            return
        self.speed_gpio.set_input(self.SPEED_PIN, True)
        self.speed_gpio.set_input(self.SPEED_PIN, False)
        self.emitted += 1
        self.missed += count - 1

    def report(self):
        return {'pulses_per_km': self.pulses_per_km, 'emitted': self.emitted,
                'acknowledged': self.acknowledged, 'missed': self.missed,
                'reverse': bool(self.reverse_gpio.inputs & self.REVERSE_PIN)}
