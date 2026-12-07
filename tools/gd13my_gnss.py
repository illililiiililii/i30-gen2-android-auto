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
