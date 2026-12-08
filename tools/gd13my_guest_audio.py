"""Bridge accepted .061 WinCE waveform PCM to bounded host playback."""

from array import array
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
import json
from math import pi, sin, tau
from pathlib import Path
import struct
from threading import Event, Lock, Thread
from time import monotonic
import wave

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R5, UC_ARM_REG_R9

from gd13my_arm import translate
from gd13my_mmio import OmapSdMa
from i30_receiver.audio import MUSIC, Pcm, PcmConverter, pcm_bytes, samples
from phase1_rom import inspect_rom, module_details

MM_PARAMS = struct.Struct('<5I')
PCM_FORMAT = struct.Struct('<HHIIHH')
WODM_OPEN, WODM_CLOSE, WODM_WRITE = 5, 6, 9
WODM_PAUSE, WODM_RESTART, WODM_RESET, WODM_SETVOLUME = 10, 11, 12, 17
DRIVER_COMMIT_RVA = 0x58f4
# After the driver stores its MMSYSERR result, R5 is the result and R9
# still points to MMDRV_MESSAGE_PARAMS. Verify the .061 instruction window.
DRIVER_COMMIT_BYTES = struct.pack('<4I', 0xe3a00001, 0xe28dd004, 0xe8bd4ff0, 0xe12fff1e)
MAX_PCM_BYTES = 4 * 1024 * 1024
QUEUE_BYTES = MUSIC.block_bytes(2000)
GUIDANCE_DEVICE = 1
GUIDANCE_DUCK = 0.25
VIRTUAL_RADIO_DEVICE = 2
VIRTUAL_RADIO_HANDLE = -1
VIRTUAL_BEEP_DEVICE = 3
VIRTUAL_BEEP_HANDLE = -2
MCBSP_RATE = 44100


@dataclass
class GuestAudioSettings:
    volume: float = 0.65
    muted: bool = False
    source: str = 'wave'
    capture_only: bool = False


@lru_cache(maxsize=2)
def virtual_micom_effect(preset):
    # The V850 exposes two DSP presets. Neither waveform is available from ROM.
    length = MUSIC.rate * 40 // 1000
    hz = {2: 960, 3: 1280}[preset]
    tone = (round(1400 * sin(pi * frame / length) ** 2 * sin(tau * hz * frame / MUSIC.rate))
            for frame in range(length))
    return pcm_bytes(sample for value in tone for sample in (value, value))


class PcmCapture:
    """Bounded, local playback sink for stock tests without speaker output."""

    def __init__(self, path):
        self.path = path
        self.file = None
        self.remaining = MUSIC.block_bytes(120_000)

    def start(self):
        self.file = wave.open(str(self.path), 'wb')
        self.file.setparams((MUSIC.channels, 2, MUSIC.rate, 0, 'NONE', 'not compressed'))

    def ready(self):
        return True

    def write(self, data):
        size = min(len(data), self.remaining)
        if size:
            self.file.writeframes(data[:size])
            self.remaining -= size

    def close(self):
        if self.file is not None:
            self.file.close()


@dataclass
class Stream:
    device: int
    format: Pcm
    bits: int
    converter: PcmConverter
    queue: bytearray = field(default_factory=bytearray)
    volume: int = 0xffffffff
    paused: bool = False
    ended: bool = False


def pcm_format(data):
    if data is None:
        return None
    encoding, channels, rate, bytes_sec, align, bits = PCM_FORMAT.unpack(data)
    if (encoding != 1 or not 8000 <= rate <= 96000 or channels not in (1, 2) or
            bits not in (8, 16) or align != channels * bits // 8 or bytes_sec != rate * align):
        return None
    return Pcm(rate, channels), bits


def guest_bytes(run, address, length):
    """Read only mapped guest RAM, including separately mapped pages."""
    if not address or not 0 < length <= MAX_PCM_BYTES or address + length > 0x100000000:
        return None
    chunks = []
    cpu = run.cpu
    while length:
        mapping = translate(cpu, address)
        count = min(length, 4096 - (address & 4095))
        if mapping is None or mapping.physical is None or not run.contains_ram(mapping.physical, count):
            return None
        chunks.append(bytes(cpu.mem_read(mapping.physical, count)))
        address += count
        length -= count
    return b''.join(chunks)


class GuestWaveTap:
    def __init__(self, run, sink):
        self.run = run
        self.sink = sink
        rom, read = inspect_rom(run.image, include_reader=True)
        row = next((row for row in rom['contents'] if row['name'] == 'saf7730wav.dll'), None)
        if row is None:
            raise ValueError('SAF7730 waveform driver is missing from the guest ROM')
        module = module_details(row, read)
        section = next((s for s in module['sections'] if
                        int(s['flags'], 16) & 0x20000000 and not int(s['flags'], 16) & 0x2000 and
                        0 <= DRIVER_COMMIT_RVA - int(s['rva'], 16) <=
                        s['stored_bytes'] - len(DRIVER_COMMIT_BYTES)), None)
        if section is None:
            raise ValueError('SAF7730 waveform driver text is not mapped')
        delta = DRIVER_COMMIT_RVA - int(section['rva'], 16)
        stored_va = int(section['stored_va'], 16) + delta
        if read(stored_va, len(DRIVER_COMMIT_BYTES))[0] != DRIVER_COMMIT_BYTES:
            raise ValueError('SAF7730 waveform driver does not match the GD13MY .061 tap')
        self.address = int(section['runtime_va'], 16) + delta
        self.physical = stored_va - int(rom['address_alias_delta'], 16)
        run.cpu.hook_add(UC_HOOK_CODE, self.accepted, begin=self.address, end=self.address)

    def accepted(self, cpu, address, _size, _data):
        if cpu.reg_read(UC_ARM_REG_R5) != 0:
            return
        code = translate(cpu, address)
        if code is None or code.physical != self.physical:
            return
        params = guest_bytes(self.run, cpu.reg_read(UC_ARM_REG_R9), MM_PARAMS.size)
        if params is None:
            return
        device, message, stream, value, flags = MM_PARAMS.unpack(params)
        if message == WODM_OPEN and not flags & 1:
            context = guest_bytes(self.run, stream, 4)
            descriptor = guest_bytes(self.run, value, 8)
            if context and descriptor:
                handle = int.from_bytes(context, 'little')
                fmt = pcm_format(guest_bytes(self.run, struct.unpack_from('<I', descriptor, 4)[0],
                                             PCM_FORMAT.size))
                if handle and fmt:
                    self.sink.open_stream(handle, device, *fmt)
                elif handle:
                    self.sink.unsupported_format()
        elif message == WODM_WRITE:
            header = guest_bytes(self.run, value, 8)
            if header:
                data, size = struct.unpack('<II', header)
                if self.sink.has_stream(stream):
                    pcm = guest_bytes(self.run, data, size)
                    if pcm is not None:
                        self.sink.push(stream, pcm)
        elif message in (WODM_CLOSE, WODM_PAUSE, WODM_RESTART, WODM_RESET, WODM_SETVOLUME):
            self.sink.control(device, stream, message, value)


class GuestAudioOutput:
    def __init__(self, output, settings, report_path=None, status=None):
        self.output = output
        self.settings = settings
        self.report_path = Path(report_path) if report_path else None
        self.status = status or (lambda _message: None)
        self.streams = {}
        self.device_volume = {}
        self.stock_media_muted = False
        self.stock_media_level = 15
        self.stats = Counter()
        self.formats = Counter()
        self.lock = Lock()
        self.closing = Event()
        self.dma = None
        self.source = 'wave'
        self.thread = Thread(target=self.play, name='GD13MY guest PCM', daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self.closing.set()
        if self.thread.is_alive():
            self.thread.join()

    def unsupported_format(self):
        with self.lock:
            self.stats['unsupported_streams'] += 1

    def attach(self, run, timer_hz):
        dma = run.dma
        if self.settings.source == 'dma' and dma is not None:
            self.source = 'dma'
            self.open_stream(0, 0, Pcm(MCBSP_RATE, 2), 16)
            self.open_stream(1, GUIDANCE_DEVICE, Pcm(MCBSP_RATE, 2), 16)
            dma.playback_sink = self.push_mcbsp
            dma.playback_abort = self.abort_mcbsp
        else:
            GuestWaveTap(run, self)
        if dma is not None:
            # The guest still needs McBSP completions when PCM is collected
            # upstream at WaveOut. Only the selected tap supplies the mixer.
            self.dma = dma
            dma.playback_clock = (timer_hz, MCBSP_RATE)

    def push_mcbsp(self, destination, data):
        handle = int(destination == OmapSdMa.MCBSP_GUIDANCE)
        with self.lock:
            self.stats['dma_guidance_bytes' if handle else 'dma_media_bytes'] += len(data)
        self.push(handle, data)

    def abort_mcbsp(self, destination):
        handle = int(destination == OmapSdMa.MCBSP_GUIDANCE)
        self.control(handle, handle, WODM_RESET, 0)

    def change_virtual_radio(self, active):
        with self.lock:
            self.streams.pop(VIRTUAL_RADIO_HANDLE, None)
            if active:
                self.streams[VIRTUAL_RADIO_HANDLE] = Stream(
                    VIRTUAL_RADIO_DEVICE, MUSIC, 16, PcmConverter(MUSIC, MUSIC)
                )

    def push_virtual_radio(self, data):
        self.push(VIRTUAL_RADIO_HANDLE, data)

    def play_micom_effect(self, preset):
        with self.lock:
            if VIRTUAL_BEEP_HANDLE in self.streams:
                self.stats['virtual_beep_coalesced'] += 1
                return
            try:
                self.streams[VIRTUAL_BEEP_HANDLE] = Stream(
                    VIRTUAL_BEEP_DEVICE, MUSIC, 16, PcmConverter(MUSIC, MUSIC),
                    queue=bytearray(virtual_micom_effect(preset)), ended=True,
                )
            except MemoryError:
                self.stats['virtual_beep_dropped'] += 1
                return
            self.stats[f'virtual_beep_preset_{preset}'] += 1

    def set_stock_media(self, muted, level):
        with self.lock:
            self.stock_media_muted = muted
            self.stock_media_level = level

    def has_stream(self, handle):
        with self.lock:
            return handle in self.streams and not self.streams[handle].ended

    def open_stream(self, handle, device, fmt, bits):
        with self.lock:
            if len(self.streams) >= 16 and handle not in self.streams:
                self.stats['stream_limit'] += 1
                return
            self.streams[handle] = Stream(device, fmt, bits, PcmConverter(fmt, MUSIC))
            self.formats[f'{fmt.rate}Hz/{fmt.channels}ch/{bits}bit'] += 1

    def control(self, device, handle, message, value):
        with self.lock:
            stream = self.streams.get(handle)
            if message == WODM_SETVOLUME:
                if stream is not None:
                    stream.volume = value
                elif not handle:
                    self.device_volume[device] = value
            elif stream is not None:
                if message == WODM_PAUSE:
                    stream.paused = True
                elif message == WODM_RESTART:
                    stream.paused = False
                elif message == WODM_RESET:
                    stream.queue.clear()
                    stream.converter = PcmConverter(stream.format, MUSIC)
                    stream.paused = False
                elif message == WODM_CLOSE:
                    stream.ended = True
                    stream.paused = False

    def push(self, handle, pcm):
        with self.lock:
            stream = self.streams.get(handle)
            if stream is None or stream.ended:
                return
            frame_bytes = stream.format.channels * stream.bits // 8
            if len(pcm) % frame_bytes:
                self.stats['malformed_buffers'] += 1
                return
            if handle == VIRTUAL_RADIO_HANDLE:
                self.stats['virtual_radio_bytes'] += len(pcm)
            else:
                self.stats['guest_buffers'] += 1
                self.stats['guest_bytes'] += len(pcm)
            # Keep the earliest audio when an oversized buffer arrives.
            room = QUEUE_BYTES - len(stream.queue)
            source_frames = min(len(pcm) // frame_bytes, room * stream.format.rate // (MUSIC.rate * MUSIC.frame_bytes))
            self.stats['dropped_source_frames'] += len(pcm) // frame_bytes - source_frames
            pcm = pcm[:source_frames * frame_bytes]
            if stream.bits == 8:
                pcm = pcm_bytes((value - 128) << 8 for value in pcm)
            converted = stream.converter.convert(pcm)
            stream.queue.extend(converted)
            self.stats['peak_stream_bytes'] = max(self.stats['peak_stream_bytes'], len(stream.queue))

    def take_block(self):
        size = MUSIC.block_bytes()
        block = array('i', [0]) * (size // 2)
        local_gain = 0.0 if self.settings.muted else self.settings.volume
        finished = []
        with self.lock:
            available = 0
            pending = []
            for handle, stream in self.streams.items():
                if stream.queue and not stream.paused:
                    chunk = bytes(stream.queue[:size])
                    del stream.queue[:size]
                    available = max(available, len(chunk))
                    guidance = stream.device == GUIDANCE_DEVICE
                    beep = handle == VIRTUAL_BEEP_HANDLE
                    if local_gain and (guidance or beep or not self.stock_media_muted):
                        device = self.device_volume.get(stream.device, 0xffffffff)
                        gain = local_gain
                        radio = handle == VIRTUAL_RADIO_HANDLE
                        if not (guidance or beep):
                            gain *= self.stock_media_level / 35
                        left = gain * (stream.volume & 0xffff) * (device & 0xffff) / (65535 ** 2)
                        right = gain * (stream.volume >> 16) * (device >> 16) / (65535 ** 2)
                        if (left or right) and any(chunk):
                            levels = [int(value * (right if i & 1 else left))
                                      for i, value in enumerate(samples(chunk))]
                            if any(levels):
                                pending.append((radio, guidance, beep, levels))
                if stream.ended and not stream.queue:
                    finished.append(handle)
            for handle in finished:
                del self.streams[handle]
            if not available:
                return None
            guide_active = any(guidance for _, guidance, _, _ in pending)
            media_active = any(not (radio or guidance or beep) for radio, guidance, beep, _ in pending)
            radio_output = False
            for radio, guidance, beep, levels in pending:
                if radio and media_active:
                    continue
                radio_output |= radio
                if guide_active and not (guidance or beep):
                    for i, value in enumerate(levels):
                        block[i] += int(value * GUIDANCE_DUCK)
                else:
                    for i, value in enumerate(levels):
                        block[i] += value
            if available < size:
                self.stats['partial_blocks'] += 1
            if any(block):
                self.stats['audible_blocks'] += 1
            if guide_active:
                self.stats['guidance_blocks'] += 1
            if media_active:
                self.stats['media_blocks'] += 1
            if radio_output:
                self.stats['virtual_radio_blocks'] += 1
            if guide_active and (media_active or radio_output):
                self.stats['guidance_and_media_blocks'] += 1
        return pcm_bytes(max(-32768, min(32767, value)) for value in block)

    def snapshot(self):
        with self.lock:
            report = {'source': self.source, 'formats': dict(self.formats),
                      'host_level': self.settings.volume, 'host_muted': self.settings.muted,
                      'stock_media_level': self.stock_media_level, 'stock_media_muted': self.stock_media_muted,
                      'virtual_radio_selected': VIRTUAL_RADIO_HANDLE in self.streams, **self.stats}
        if self.dma is not None:
            report.update(dma_half_frames=self.dma.playback_halves, dma_completed_frames=self.dma.playback_transfers)
        return report

    def report(self):
        if self.report_path is None:
            return
        report = self.snapshot()
        staging = self.report_path.with_suffix('.tmp')
        try:
            staging.write_text(json.dumps(report, indent=2), encoding='utf-8')
            staging.replace(self.report_path)
        except OSError:
            # A reader or full log volume must not stop the speaker stream.
            with self.lock:
                self.stats['report_errors'] += 1

    def play(self):
        opened = False
        next_report = monotonic() + 2
        try:
            while not self.closing.is_set():
                if monotonic() >= next_report:
                    self.report()
                    next_report = monotonic() + 2
                if not opened or self.output.ready():
                    data = self.take_block()
                    if data is not None:
                        if not opened:
                            self.output.start()
                            opened = True
                            endpoint = 'WAV 캡처' if self.settings.capture_only else 'Windows 스피커'
                            self.status(f'게스트 PCM ({self.source}) · {endpoint}')
                        self.output.write(data)
                        with self.lock:
                            self.stats['host_blocks'] += 1
                        continue
                self.closing.wait(0.008)
        except (OSError, MemoryError) as exc:
            self.status(f'게스트 오디오 오류 · {exc}')
            with self.lock:
                self.stats['output_errors'] += 1
        finally:
            try:
                self.output.close()
            except OSError as exc:
                self.status(f'게스트 오디오 정리 오류 · {exc}')
                with self.lock:
                    self.stats['output_errors'] += 1
            self.report()
