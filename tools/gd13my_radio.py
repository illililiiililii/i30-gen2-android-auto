"""Virtual FM/AM tuner at the GD13MY MICOM radio-status boundary."""

from math import sin, tau

from i30_receiver.audio import MUSIC, pcm_bytes


class VirtualRadio:
    BANDS = {0x81: 'FM1', 0x82: 'FM2', 0x71: 'AM'}
    FM = {88100: 74, 94500: 96, 101100: 100, 107700: 62}
    AM = {603: 64, 999: 93, 1134: 54}
    TUNE = {0x24: 1, 0x25: -1}
    SEEK = {0x27: 1, 0x28: -1}

    def __init__(self):
        self.band = 0x81
        self.frequencies = {0x81: 94500, 0x82: 101100, 0x71: 999}
        self.revision = 0
        self.status_reports = 0
        self.selected = self.monitor = False
        self.audio_frequency = None
        self.audio_payload = b''
        self.next_audio = 0.0

    @property
    def monitored_station(self):
        frequency = self.frequencies[self.band]
        if self.selected and self.monitor and frequency in self.preset_stations():
            return self.band, frequency
        return None

    def audio_block(self, station, now):
        """Supply a short, repeatable PCM marker for a selected virtual station."""
        if station != self.audio_frequency:
            self.audio_frequency = station
            self.next_audio = 0.0
            if station is not None:
                _, frequency = station
                cycles = 5 + sorted(self.preset_stations()).index(frequency)
                count = MUSIC.block_bytes() // MUSIC.frame_bytes
                samples = (round(1000 * sin(tau * cycles * frame / count)) for frame in range(count))
                self.audio_payload = pcm_bytes(sample for value in samples for sample in (value, value))
        if station is None or now < self.next_audio:
            return None
        self.next_audio = now + MUSIC.block_bytes() / (MUSIC.frame_bytes * MUSIC.rate)
        return self.audio_payload

    def select(self, band):
        if band not in self.BANDS:
            raise ValueError('Unknown virtual radio band')
        if band != self.band:
            self.band = band
            self.revision += 1

    def preset_stations(self):
        return self.AM if self.band == 0x71 else self.FM

    def tune(self, direction, *, seek=False):
        start, end, step = (531, 1602, 9) if self.band == 0x71 else (87500, 108000, 100)
        current = self.frequencies[self.band]
        if seek:
            stations = sorted(self.preset_stations(), reverse=direction < 0)
            frequency = next((item for item in stations if direction * (item - current) > 0), stations[0])
        else:
            positions = (end - start) // step + 1
            frequency = start + (((current - start) // step + direction) % positions) * step
        if frequency != current:
            self.frequencies[self.band] = frequency
            self.revision += 1

    def status_packet(self, band=None):
        # V850 0x3d264 builds the 15-argument basic status. LibRadio .061
        # 0x103408 reads the band, tuning index, and ready state.
        band = self.band if band is None else band
        frequency = self.frequencies[band]
        index = frequency // 9 - 59 if band == 0x71 else (frequency - 87500) // 100
        self.status_reports += 1
        return bytes((band, 0x10, 0x59, band, index, 0x10)) + bytes(12)

    def receive(self, request):
        if len(request) < 3:
            return None
        band, length, command, *parameters = request
        if band not in self.BANDS or length != len(parameters) + 1:
            return None
        if command == 0x49 and length == 2 and parameters[0] in self.BANDS:
            return self.status_packet(parameters[0])
        if command == 1 and length == 1:
            self.select(band)
        elif command in self.TUNE and length == 2 and parameters == [0]:
            self.select(band)
            self.tune(self.TUNE[command])
        elif command in self.SEEK and length == 1:
            self.select(band)
            self.tune(self.SEEK[command], seek=True)
        else:
            return None
        return self.status_packet()

    def report(self):
        frequency = self.frequencies[self.band]
        return {'band': self.BANDS[self.band], 'frequency_khz': frequency,
                'virtual_signal': self.preset_stations().get(frequency, 0),
                'status_reports': self.status_reports}
