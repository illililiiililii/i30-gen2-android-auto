"""Send an Android Auto test frame over the GD13MY guest's virtual USB port."""

import argparse
from fractions import Fraction
from io import BytesIO
import json
from math import cos, hypot, sin, tau
from pathlib import Path
from queue import SimpleQueue
import re
import shutil
import ssl
import struct
import subprocess
import sys
from hashlib import sha256
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, process_time
import wave

import av
from pyfatfs.PyFatFS import PyFatFS

import emulate_gd13my as kernel
from build_ce_minimal import import_assembly, native_sections, pe_image
from build_gd13my_aa_lab import AV_PATH
from build_gd13my_diska import PARTITION_OFFSET
from gd13my_display import RGB565
from gd13my_guest_memory import sample_free_pages
from gd13my_mmio import ReadOnlyHsMmc
from gd13my_musb import INTRTX, HostMusb, UsbTransferError, UsbTransferPending
from gd13my_software_gl import GuestGL
from inspect_ce_pe import inspect as inspect_ce_pe, rom_exports
from patch_gd13my_display import DISPLAY_HASHES
from patch_gd13my_settings import NAVIGATION, verify_stock
from summarize_gd13my_field_log import LOG_LIMIT, summarize as summarize_field_log
from view_gd13my import (AppPartitionOverlay, DISK_START_LBA, IgnoreViewerMessages,
                         NAVIGATION_MENU_ACK, NAVIGATION_MENU_PACKET,
                         TOUCH_SAMPLE_TICKS, WindowedRun, navigation_consent_point)

sys.path.insert(0, str(kernel.ROOT / 'src'))
from i30_receiver import schema
from i30_receiver.audio import MUSIC, pcm_bytes, samples
from i30_receiver.mock import test_identity
from i30_receiver.protocol import INPUT, INPUT_CHANNEL, input_code
from i30_receiver.tls import TlsRecords
from i30_receiver.wire import CONTROL, ENCRYPTED, FrameReader, Message, ProtocolError, Reassembler, encode

API = ('GetModuleHandleW', 'RegisterClassW', 'CreateWindowExW', 'DefWindowProcW', 'SetForegroundWindow',
       'GetForegroundWindow', 'ShowWindow', 'SetWindowPos', 'GetMessageW', 'DispatchMessageW',
       'CreateProcessW', 'CloseHandle', 'WaitForSingleObject', 'OutputDebugStringW', 'ExitThread', 'Sleep')
FIRST_FRAME = b'i30 CE projection frame presented.'
DISPLAY_RELEASED = b'i30 CE projection released the display.'
MANUAL_DESTROYED = b'event=manual_session_ended_window_destroyed'
LISTENER_STOPPED = b'Android Auto projection listener stopped.'
LCD_SIZE = (800, 480)
LCD_RGB_ERROR_LIMIT = 8
GUEST_TICKS_PER_SECOND = 32768
VIDEO_CHANNEL = 3
SENSOR_CHANNEL = 2
SENSOR_NIGHT_MODE = 10
UPDATE_UI_CONFIG_REQUEST = 0x8009
UPDATE_UI_CONFIG_REPLY = 0x800A
SHARED = 'aap_protobuf.service.media.shared.message.'


def guest_elapsed_ms(start, end):
    if start is None or end is None:
        return None
    return round((end - start) * 1000 / GUEST_TICKS_PER_SECOND, 3)


def parse_ui_update(data):
    """Read the single UiConfig field shared by 0x8009 and 0x800A bodies."""
    if not data or data[0] != 0x0a:
        raise ProtocolError('UiConfig update is missing field 1')
    offset, length, shift = 1, 0, 0
    while True:
        if offset >= len(data) or shift > 21:
            raise ProtocolError('UiConfig update has an invalid length')
        byte = data[offset]
        offset += 1
        length |= (byte & 127) << shift
        if not byte & 128:
            break
        shift += 7
    if offset + length != len(data):
        raise ProtocolError('UiConfig update length does not match the message')
    return schema.parse(SHARED + 'UiConfig', data[offset:offset + length])


def wrap_ui_update(config):
    body = config.SerializeToString()
    return b'\x0a' + bytes((len(body),)) + body


def ui_config_summary(config):
    def read(field):
        return {name: getattr(field, name) for name in ('top', 'bottom', 'left', 'right')}
    return {name: read(getattr(config, name)) for name in
            ('margins', 'content_insets', 'stable_content_insets') if config.HasField(name)}


def build_probe(compiler, scratch, lcd_bench, owned_window, calibrate, audio_query=False):
    source = kernel.ROOT / 'src/ce'
    imports, elf = scratch / 'probe.S', scratch / 'probe.elf'
    api = (*API, 'waveOutOpen', 'waveInOpen', 'waveOutGetNumDevs', 'waveInGetNumDevs',
           'waveOutGetDevCaps', 'waveInGetDevCaps') if audio_query else API
    imports.write_text(import_assembly(rom_exports(), api), encoding='ascii')
    bench = ['-DI30_VIRTUAL_LCD_BENCH'] if lcd_bench else []
    if owned_window:
        bench.append('-DI30_TEST_OWNED_WINDOW')
    if calibrate:
        bench.append('-DI30_WAIT_FOR_CALIBRATION')
    if audio_query:
        bench.append('-DI30_TEST_WAVE_QUERY')
    subprocess.run([compiler, *bench, '-march=armv4t', '-marm', '-Os', '-Wall', '-Wextra', '-Werror',
                    '-ffreestanding', '-fshort-wchar', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
                    '-nostdlib', '-static', f'-Wl,-T,{source / "ce_minimal.ld"}', '-o', elf,
                    source / 'ce_aa_virtual_phone_probe.c', imports, '-lc', '-lgcc'],
                   check=True, timeout=40)
    return bytes(pe_image(*native_sections(elf), api=api))


def test_picture(yuv=(81, 90, 240), *, frame=None):
    encoder = av.CodecContext.create('libx264', 'w')
    encoder.width, encoder.height = LCD_SIZE
    encoder.pix_fmt = 'yuv420p'
    encoder.options = {'preset': 'ultrafast', 'tune': 'zerolatency', 'profile': 'baseline'}
    if frame is None:
        frame = av.VideoFrame(*LCD_SIZE, 'yuv420p')
        for plane, color in zip(frame.planes, yuv):
            plane.update(bytes([color]) * plane.buffer_size)
    else:
        frame = frame.reformat(format='yuv420p')
    return b''.join(bytes(packet) for packet in (*encoder.encode(frame), *encoder.encode(None)))


def read_lcd_image(source):
    with av.open(source) as image:
        frame = next(image.decode(video=0), None)
    if frame is None or (frame.width, frame.height) != LCD_SIZE:
        raise ValueError('Expected a decodable 800×480 image')
    return frame


def packed_rgb(frame):
    plane = frame.reformat(format='rgb24').planes[0]
    raw = memoryview(plane)
    pitch = plane.line_size
    return b''.join(raw[row * pitch:row * pitch + frame.width * 3] for row in range(frame.height))


def clear_virtual_phone_inputs(files, navi):
    # Only operate on the disposable FAT copy. CE prefers DER to PEM, so
    # leaving any DER file can silently select the previous test identity.
    # Remove old chains first to avoid stale FREE_CLUSTER entries on overwrite.
    names = ['i30-aare.opt', 'i30-aare-peer-sha256.txt']
    for stem in ('ca', 'client', 'client-key'):
        names.extend(f'i30-aare-{stem}.{ext}' for ext in ('der', 'pem'))
    for name in names:
        if files.exists(navi + name):
            files.remove(navi + name)


class VirtualPhone:
    """An AOA accessory with a mutual TLS server and one H.264 source."""

    control_packet_size = 64
    device_descriptor = bytes.fromhex('1201000200000040d118002d000100000001')
    config_descriptor = bytes.fromhex('09022000010100c0320904000002ff0000000705810200020007050102000200')

    def __init__(self, context, frame, *, close_after_frame=True, interleave_control=False,
                 ui_config_experiment=False, ui_config_discovery=False):
        self.controller = HostMusb(self)
        self.context = context
        self.tls = TlsRecords(context, server=True)
        self.reader, self.reassembler = FrameReader(), Reassembler()
        self.outgoing = bytearray()
        self.frame = frame
        self.close_after_frame = close_after_frame
        self.interleave_control = interleave_control
        self.version = self.discovery = self.audio_released = False
        self.acks = 0
        self.pongs = 0
        self.input_advertised = self.input_bound = False
        self.night_mode = None
        self.night_sensor_started = False
        self.drop_after_discovery = False
        self.touches = []
        self.focus = 0
        self.focus_history = []
        self.transfers = []
        self.ui_config_experiment = ui_config_experiment
        self.ui_config_discovery = ui_config_discovery
        self.ui_config_requests = []
        self.ui_config_replies = []
        self.discovery_ui_configs = []
        self.reset()

    def reset(self):
        self.configuration = 0

    def reconnect(self):
        self.controller.set_cable(True, high_speed=True)

    def poll(self):
        return False

    def control(self, setup, _payload):
        request_type, request, value, _, length = setup
        if request_type == 0x80 and request == 6:
            return {1: self.device_descriptor, 2: self.config_descriptor}.get(value >> 8, b'')[:length]
        if request_type == 0x80 and request == 8:
            return bytes([self.configuration])
        if request_type == 0 and request == 9:
            self.configuration = value
        return bytes(min(length, 2)) if request == 0 else b''

    def read(self, address, size):
        if address != 0x81:
            raise UsbTransferError('Unknown virtual phone IN endpoint')
        packet = bytes(self.outgoing[:size])
        del self.outgoing[:size]
        if len(self.transfers) < 125:
            self.transfers.append(('in', len(packet)))
        return packet

    def write(self, address, data):
        if address != 1:
            raise UsbTransferError('Unknown virtual phone OUT endpoint')
        if len(self.transfers) < 125:
            self.transfers.append(('out', len(data)))
        for frame in self.reader.feed(data):
            plain = self.tls.decrypt(frame.payload) if frame.flags & ENCRYPTED else frame.payload
            message = self.reassembler.push(frame, plain)
            if message:
                self.handle(message)

    def send(self, code, data=b'', *, channel=0, flags=ENCRYPTED, fragment_size=0x4000, interleave_ping=False):
        encrypt = self.tls.encrypt if flags & ENCRYPTED else None
        if interleave_ping and len(data) + 2 <= fragment_size:
            raise ValueError('Interleaved control test requires a fragmented video frame')
        for index, frame in enumerate(encode(Message(channel, flags, code, data), encrypt, fragment_size)):
            self.outgoing.extend(frame)
            if index == 0 and interleave_ping:
                self.send(11, b'\x08\x7b')

    def handle(self, message):
        channel, code, data = message.channel, message.code, message.payload
        if channel == 0 and code == 1 and data == bytes.fromhex('00010006'):
            self.version = True
            self.send(2, bytes.fromhex('000100070000'), flags=0)
        elif channel == 0 and code == 3:
            reply = self.tls.handshake(data)
            if reply:
                self.send(3, reply, flags=0)
        elif channel == 0 and code == 4 and data == b'\x08\x00' and self.tls.ready:
            self.send(5, b'\x2a\x04Test')
        elif channel == 0 and code == 6:
            services = schema.parse(schema.CTL + 'ServiceDiscoveryResponse', data)
            self.discovery = VIDEO_CHANNEL in [item.id for item in services.channels]
            if self.drop_after_discovery:
                return
            for service in services.channels:
                if service.id != VIDEO_CHANNEL or not service.HasField('media_sink_service'):
                    continue
                for video in service.media_sink_service.video_configs:
                    if video.HasField('ui_config'):
                        self.discovery_ui_configs.append(ui_config_summary(video.ui_config))
            touch = next((item.input_source_service for item in services.channels if item.id == INPUT_CHANNEL), None)
            sensors = next((item.sensor_source_service for item in services.channels
                            if item.id == SENSOR_CHANNEL and item.HasField('sensor_source_service')), None)
            if sensors is not None:
                assert [sensor.sensor_type for sensor in sensors.sensors] == [SENSOR_NIGHT_MODE]
                self.send(7, b'\x08\x00\x10\x02', channel=SENSOR_CHANNEL, flags=CONTROL | ENCRYPTED)
            if touch is not None:
                assert [(item.width, item.height) for item in touch.touchscreen] == [LCD_SIZE]
                assert not touch.keycodes_supported
                self.input_advertised = True
                self.send(7, b'\x08\x00\x10\x01', channel=INPUT_CHANNEL, flags=CONTROL | ENCRYPTED)
            if self.discovery:
                self.send(18, b'\x08\x01')
        elif channel == SENSOR_CHANNEL and code == 8 and data == b'\x08\x00':
            self.send(0x8001, bytes((8, SENSOR_NIGHT_MODE, 16, 0)), channel=SENSOR_CHANNEL)
        elif channel == SENSOR_CHANNEL and code == 0x8002 and data == b'\x08\x00':
            self.night_sensor_started = True
        elif channel == SENSOR_CHANNEL and code == 0x8003:
            assert self.night_sensor_started and data in (b'\x52\x02\x08\x00', b'\x52\x02\x08\x01')
            self.night_mode = bool(data[-1])
        elif channel == INPUT_CHANNEL and code == 8 and data == b'\x08\x00':
            self.send(input_code('KEY_BINDING_REQUEST'), channel=INPUT_CHANNEL)
        elif channel == INPUT_CHANNEL and code == input_code('KEY_BINDING_RESPONSE') and data == b'\x08\x00':
            self.input_bound = True
        elif channel == INPUT_CHANNEL and code == input_code('INPUT_REPORT') and self.input_bound:
            report = schema.parse(INPUT + 'message.InputReport', data)
            touch = report.touch_event
            if not report.HasField('touch_event') or touch.action_index != 0 or len(touch.pointer_data) != 1:
                raise ProtocolError('Expected a single-pointer touch report')
            point, = touch.pointer_data
            if (point.pointer_id or not 0 <= point.x < LCD_SIZE[0] or not 0 <= point.y < LCD_SIZE[1] or
                    (self.touches and report.timestamp <= self.touches[-1]['timestamp_us'])):
                raise ProtocolError('Invalid touch coordinates, pointer ID or timestamp')
            event = {'action': touch.action, 'x': point.x, 'y': point.y, 'timestamp_us': report.timestamp}
            self.touches.append(event)
            self.touch_report(event)
        elif channel == 0 and code == 15:
            self.send(16)
        elif channel == 0 and code == 19 and data == b'\x08\x03\x10\x01':
            self.audio_released = True
        elif channel == 0 and code == 19 and data in (b'\x08\x03\x10\x00', b'\x08\x06\x10\x00'):
            self.audio_released = data[1] == 3
            self.send(7, b'\x08\x00\x10\x03', channel=3, flags=CONTROL | ENCRYPTED)
        elif channel == 3 and code == 8 and data == b'\x08\x00':
            self.send(0x8000, b'\x08\x03', channel=3)
        elif channel == 3 and code == 0x8003 and data == bytes((8, 2, 16, 1, 26, 1, 0)):
            self.send(0x8001, b'\x08\x23\x10\x00', channel=3)
            self.send(0x8007, b'\x10\x01', channel=3)
        elif channel == VIDEO_CHANNEL and code == 0x8008 and data in (b'\x08\x01\x10\x00', b'\x08\x01\x10\x01',
                                                                     b'\x08\x02\x10\x00', b'\x08\x02\x10\x01'):
            self.focus = data[1]
            self.focus_history.append(self.focus)
            self.video_focus()
        elif channel == 3 and code == 0x8004 and data == b'\x08\x23\x10\x01':
            self.video_ack()
        elif channel == VIDEO_CHANNEL and code == UPDATE_UI_CONFIG_REQUEST:
            if not self.ui_config_experiment:
                raise ProtocolError('Unexpected head unit UI config request')
            config = parse_ui_update(data)
            self.ui_config_requests.append(ui_config_summary(config))
            reply = wrap_ui_update(config)
            self.ui_config_replies.append(ui_config_summary(config))
            self.send(UPDATE_UI_CONFIG_REPLY, reply, channel=VIDEO_CHANNEL)
        elif channel == 0 and code == 12 and data == b'\x08\x7b' and self.interleave_control:
            self.pongs += 1
        elif channel == 0 and code == 12 and not self.close_after_frame:
            self.send(11, b'\x08\x01')
        elif channel != 0 or code != 16:
            raise ProtocolError(f'Unexpected virtual phone response {channel}:{code:#x}')

    def touch_report(self, _event):
        pass

    def video_focus(self):
        if self.focus == 1:
            self.send(0, bytes(8) + self.frame, channel=VIDEO_CHANNEL, fragment_size=1200,
                      interleave_ping=self.interleave_control)

    def video_ack(self):
        self.acks += 1
        if self.close_after_frame:
            self.send(15, b'\x08\x01')
        else:
            self.send(11, b'\x08\x01')


class StreamingPhone(VirtualPhone):
    """Paced H.264 source that updates the next frame on a received touch-up."""

    def __init__(self, context, frames, fps):
        super().__init__(context, None, close_after_frame=False)
        self.frames, self.fps = frames, fps
        self.clock = lambda: 0
        self.after_reverse = False
        self.encoder = av.CodecContext.create('libx264', 'w')
        self.encoder.width, self.encoder.height = LCD_SIZE
        self.encoder.pix_fmt = 'yuv420p'
        self.encoder.time_base = Fraction(1, fps)
        self.encoder.options = {'preset': 'ultrafast', 'tune': 'zerolatency', 'profile': 'baseline',
                                'g': str(fps), 'sc_threshold': '0'}
        self.sent = 0
        self.next_tick = 0
        self.ping_tick = 0
        self.feedback = False
        self.feedback_frame = None
        self.timing = []
        self.in_flight = None
        self.on_touch = None
        self.video_paused = False
        self.quiescing = False
        self.pings_sent = 0

    def touch_report(self, event):
        if self.on_touch is not None:
            self.on_touch(event)
        if event['action'] == 1:
            self.feedback = True
            if self.feedback_frame is None and self.sent == self.frames:
                self.frames += 1

    def handle(self, message):
        if message.channel == 0 and message.code == 12:
            self.pongs += 1
        else:
            super().handle(message)

    def video_focus(self):
        self.poll()

    def video_ack(self):
        if self.in_flight is None:
            raise ProtocolError('Received an ACK without a pending video frame')
        start, ticks, size, keyframe = self.in_flight
        self.timing.append({'ack_ms': round(1000 * (monotonic() - start), 3), 'guest_ticks': self.clock() - ticks,
                            'bytes': size, 'keyframe': keyframe})
        self.in_flight = None
        self.acks += 1

    def poll(self):
        if self.quiescing or not self.tls.ready or not self.discovery:
            return False
        ticks = self.clock()
        if (self.encoder is not None and not self.video_paused and self.focus == 1 and self.in_flight is None and
                self.sent < self.frames and ticks >= self.next_tick):
            frame = av.VideoFrame(*LCD_SIZE, 'yuv420p')
            # Only post-reverse frames are blue. A retained green surface or
            # a focus response without a new picture must not pass this test.
            values = (41, 240, 110) if self.after_reverse else (145, 54, 34) if self.feedback else (81, 90, 240)
            for plane, color in zip(frame.planes, values):
                plane.update(bytes((color,)) * plane.buffer_size)
            # A moving 64x32 marker changes P-frames without obscuring the LCD sample points.
            luma = memoryview(frame.planes[0])
            x = self.sent * 11 % (LCD_SIZE[0] - 64)
            for row in range(16, 48):
                pos = row * frame.planes[0].line_size + x
                luma[pos:pos + 64] = b'\xeb' * 64
            frame.pts = self.sent
            packets = self.encoder.encode(frame)
            data = b''.join(bytes(packet) for packet in packets)
            if not data:
                raise ProtocolError('The low-latency test encoder buffered a frame')
            self.sent += 1
            if self.feedback and self.feedback_frame is None:
                self.feedback_frame = self.sent
            self.in_flight = monotonic(), ticks, len(data), any(packet.is_keyframe for packet in packets)
            self.next_tick = ticks + GUEST_TICKS_PER_SECOND // self.fps
            self.send(0, struct.pack('>Q', ticks * 1_000_000 // GUEST_TICKS_PER_SECOND) + data,
                      channel=VIDEO_CHANNEL, fragment_size=1200)
            return True
        if ticks >= self.ping_tick:
            self.ping_tick = ticks + GUEST_TICKS_PER_SECOND // 2
            self.pings_sent += 1
            self.send(11, b'\x08\x01')
            return True
        return False


class GearheadStartupPhone(StreamingPhone):
    """Replay the common 20:05/21:31 Gearhead prefix and vary the focus initiator."""

    AUDIO, MIC = 4, 5
    OPEN, OPENED, SETUP, CONFIG = 7, 8, 0x8000, 0x8003
    SETUP_READY = bytes((8, 2, 16, 1, 26, 1, 0))

    def __init__(self, context, frames, fps, startup, av_mode, audio_route=None, pcm_hz=None):
        super().__init__(context, frames, fps)
        self.startup, self.av_mode = startup, av_mode
        self.audio_route = audio_route
        self.expect_usb_audio = audio_route != 'stock-bt'
        self.advertised_channels = []
        self.opens = iter(())
        self.steps = []
        self.focus_due = None
        self.focus_wait_started = None
        self.startup_configured = False
        self.video_focus_granted = False
        self.video_started = False
        self.playback_ack = False
        self.playback_restart_ack = False
        self.mic_status = None
        self.mic_closed = False
        self.mic_bytes = 0
        self.mic_blocks = 0
        self.mic_session = None
        self.mic_timestamp = -1
        self.mic_nonzero = False
        self.pcm_hz = pcm_hz
        self.pcm_payload = bytes(8 + MUSIC.block_bytes()) if pcm_hz is None else capture_tone(pcm_hz)
        self.pcm_burst = 24 if pcm_hz is not None else 1
        self.pcm_session = None
        self.pcm_remaining = 0
        self.pcm_due = None
        self.pcm_stopped = False
        self.pcm_start_tick = None
        self.pcm_last_ack_tick = None

    def start_playback(self, session):
        self.pcm_session = session
        if self.pcm_hz is not None:
            self.pcm_payload = capture_tone(self.pcm_hz + (50 if session == 37 else 0))
        self.pcm_remaining = self.pcm_burst
        self.send(0x8001, bytes((8, session, 16, 0)), channel=self.AUDIO)
        self.pcm_due = monotonic()
        self.pump_playback()

    def awaiting_pcm(self):
        if self.pcm_hz is None or self.pcm_start_tick is None or self.pcm_stopped:
            return False
        now = self.clock()
        last_progress = self.pcm_last_ack_tick if self.pcm_last_ack_tick is not None else self.pcm_start_tick
        # Wait for a progressing stream even if the video and PCM together
        # exceed the initial budget. Silence and a missing ACK remain bounded.
        return (now - last_progress < 20 * GUEST_TICKS_PER_SECOND
                and now - self.pcm_start_tick < 60 * GUEST_TICKS_PER_SECOND)

    def pump_playback(self):
        # The phone keeps time while the guest CPU sleeps waiting on USB.
        if self.pcm_due is None or self.quiescing or monotonic() < self.pcm_due:
            return
        self.pcm_due = None
        if self.pcm_remaining:
            self.pcm_remaining -= 1
            self.send(0, self.pcm_payload, channel=self.AUDIO, fragment_size=1216)
        else:
            self.send(0x8002, channel=self.AUDIO)
            if self.pcm_session == 36:
                self.start_playback(37)
            else:
                self.pcm_stopped = True

    def open_next(self):
        channel = next(self.opens, None)
        if channel is None:
            self.send(self.SETUP, b'\x08\x03', channel=VIDEO_CHANNEL)
        else:
            self.send(self.OPEN, bytes((8, 0, 16, channel)), channel=channel, flags=CONTROL | ENCRYPTED)

    def read(self, address, size):
        if self.startup_configured and not self.video_started and not self.outgoing:
            raise UsbTransferPending
        return super().read(address, size)

    def poll(self):
        if self.focus_due is not None and self.clock() >= self.focus_due:
            self.focus_due = None
            self.send(0x8007, b'\x08\x00\x10\x01', channel=VIDEO_CHANNEL)
            self.steps.append('phone-video-focus-request')
        activity = super().poll() if self.video_started else False
        self.pump_playback()
        if self.outgoing and self.controller.pending_reads:
            activity = self.controller.retry_bulk_reads() or activity
        return activity

    def focus_ready(self):
        self.startup_configured = True
        self.focus_wait_started = monotonic()
        if self.startup == 'request' and not self.video_focus_granted:
            self.focus_due = self.clock() + GUEST_TICKS_PER_SECOND * 376 // 1000
        self.maybe_start_video()

    def maybe_start_video(self):
        if self.startup_configured and self.video_focus_granted and not self.video_started:
            self.send(0x8001, b'\x08\x23\x10\x00', channel=VIDEO_CHANNEL)
            self.steps.append('video-start')
            self.video_started = True

    def handle(self, message):
        channel, code, data = message.channel, message.code, message.payload
        if (channel, code) == (0, 6):
            sdp = schema.parse(schema.CTL + 'ServiceDiscoveryResponse', data)
            advertised = {service.id: service for service in sdp.channels}
            channels = (VIDEO_CHANNEL, INPUT_CHANNEL, SENSOR_CHANNEL)
            if self.expect_usb_audio:
                channels += (self.AUDIO, self.MIC)
                assert advertised[self.AUDIO].media_sink_service.available_type == 1
                assert advertised[self.MIC].media_source_service.available_type == 1
            assert set(advertised) == set(channels)
            self.advertised_channels = sorted(advertised)
            self.opens = iter(channels)
            assert [sensor.sensor_type for sensor in advertised[SENSOR_CHANNEL].sensor_source_service.sensors] == [SENSOR_NIGHT_MODE]
            self.discovery = self.input_advertised = True
            self.steps.append('discovery')
            self.send(18, b'\x08\x01')
        elif (channel, code) == (0, 19):
            self.audio_released = True  # The existing report uses this for a received focus decision.
            self.steps.append(f'audio-focus-{data[1]}')
            # Only the solicited startup decision starts channel discovery.
            if data[2:] == b'\x10\x00':
                if self.audio_route in ('stock-bt', 'stock-bt-compat'):
                    assert data == b'\x08\x03\x10\x00'
                self.open_next()
        elif code == self.OPENED and channel in (1, 2, 3, 4, 5):
            assert data == b'\x08\x00'
            self.steps.append(f'open-{channel}')
            self.open_next()
        elif (channel, code) == (VIDEO_CHANNEL, self.CONFIG):
            assert data == self.SETUP_READY
            self.steps.append('video-setup')
            self.send(input_code('KEY_BINDING_REQUEST'), channel=INPUT_CHANNEL)
        elif (channel, code) == (INPUT_CHANNEL, input_code('KEY_BINDING_RESPONSE')):
            super().handle(message)
            self.send(0x8001, bytes((8, SENSOR_NIGHT_MODE, 16, 0)), channel=SENSOR_CHANNEL)
        elif (channel, code) == (SENSOR_CHANNEL, 0x8003):
            super().handle(message)
            if not self.startup_configured:
                self.steps.append('night-sensor-event')
                if self.expect_usb_audio:
                    self.send(self.SETUP, b'\x08\x01', channel=self.AUDIO)
                else:
                    self.focus_ready()
        elif (channel, code) == (self.AUDIO, self.CONFIG):
            assert data == self.SETUP_READY
            self.steps.append('playback-setup')
            self.focus_ready()
        elif (channel, code) == (VIDEO_CHANNEL, 0x8008):
            assert data[:1] == b'\x08' and data[2:3] == b'\x10'
            self.steps.append(f'video-focus-{data[1]}-unsolicited-{data[3]}')
            if not self.video_started:
                self.video_focus_granted = data[1] == 1 and (data[3] == 1 or self.startup == 'request')
            if self.video_focus_granted:
                self.focus_due = None
                self.maybe_start_video()
            super().handle(message)
        elif (channel, code) == (self.AUDIO, 0x8004):
            assert data == bytes((8, self.pcm_session, 16, 1))
            self.pcm_last_ack_tick = self.clock()
            if not self.pcm_remaining:
                if self.pcm_session == 36:
                    self.playback_ack = True
                else:
                    self.playback_restart_ack = True
            # DMA legitimately returns the tail after the transport ACK. Keep
            # the channel open long enough to capture it before WaveOut resets.
            delay_ms = (20 if self.pcm_remaining else 350) if self.pcm_burst > 1 else 0
            self.pcm_due = monotonic() + delay_ms / 1000
            self.pump_playback()
        elif (channel, code) == (self.MIC, self.CONFIG):
            assert data == self.SETUP_READY
            self.send(0x8005, b'\x08\x01\x20\x01', channel=self.MIC)
        elif (channel, code) == (self.MIC, 0x8006):
            result = schema.parse('aap_protobuf.service.media.source.message.MicrophoneResponse', data)
            if self.mic_status is None:
                self.mic_status = result.status
                if self.av_mode == 'mic-pcm' and result.status == 0:
                    if not result.HasField('session_id'):
                        raise ValueError('Missing microphone session id')
                    self.mic_session = result.session_id
                else:
                    self.send(0x8005, b'\x08\x00', channel=self.MIC)
            else:
                self.mic_closed = result.status == 0
        elif (channel, code) == (self.MIC, 0):
            if len(data) <= 8 or (len(data) - 8) % 2:
                raise ValueError('Missing or truncated microphone PCM')
            self.mic_bytes += len(data) - 8
            if self.av_mode == 'mic-pcm':
                stamp = int.from_bytes(data[:8], 'big')
                if self.mic_session is None or stamp <= self.mic_timestamp or self.mic_closed:
                    raise ValueError('Unexpected microphone session or timestamp')
                self.mic_timestamp = stamp
                self.mic_blocks += 1
                self.mic_nonzero |= any(data[8:])
                ack = schema.message('aap_protobuf.service.media.source.message.Ack')(
                    session_id=self.mic_session, ack=1)
                self.send(0x8004, ack.SerializeToString(), channel=self.MIC)
                if self.mic_blocks == 3:
                    self.send(0x8005, b'\x08\x00', channel=self.MIC)
        else:
            super().handle(message)

    def video_ack(self):
        super().video_ack()
        if self.acks == 1:
            if self.av_mode in ('playback', 'both'):
                self.pcm_start_tick = self.clock()
                self.start_playback(36)
            if self.av_mode in ('microphone', 'both', 'mic-pcm'):
                self.send(self.SETUP, b'\x08\x01', channel=self.MIC)


def capture_tone(hz):
    tone = (round(4000 * sin(tau * hz * frame / MUSIC.rate))
            for frame in range(MUSIC.block_bytes() // MUSIC.frame_bytes))
    return bytes(8) + pcm_bytes(sample for value in tone for sample in (value, value))


def captured_tones(path, frequencies):
    """Require the expected tone in actual host PCM for each USB peer."""
    counts = dict.fromkeys(frequencies, 0)
    if not path.is_file():
        return counts
    length = MUSIC.block_bytes() // MUSIC.frame_bytes
    references = {hz: tuple((cos(tau * hz * i / MUSIC.rate), sin(tau * hz * i / MUSIC.rate))
                            for i in range(length)) for hz in counts}
    with wave.open(str(path), 'rb') as clip:
        block = clip.readframes(length)
        while len(block) == MUSIC.block_bytes():
            channel = samples(block)[::2]
            if any(channel):
                rms = (sum(value * value for value in channel) / length) ** 0.5
                for hz, basis in references.items():
                    real, imag = 0.0, 0.0
                    for value, (x, y) in zip(channel, basis):
                        real += value * x
                        imag += value * y
                    if 2 * hypot(real, imag) / length >= max(16, rms):
                        counts[hz] += 1
            block = clip.readframes(length)
    return counts


PROJECTION_SAMPLE_POINTS = ((400, 240), (200, 120), (600, 360))


def sample_uyvy_overlay(display, read_ram, contains_ram):
    """Sample the unscaled, full-screen OMAP3 UYVY plane used by this test."""
    size = ((480 - 1) << 16) | (800 - 1)
    for plane in (0x14c, 0xbc):  # VID2 and VID1, relative to DISPC.
        base, position, output, attributes, row_inc, pixel_inc, picture = (
            display.reg(plane + off) for off in (0, 8, 12, 16, 28, 32, 40))
        if (attributes & 0x1f != 0x17 or position or output != size or picture != size or
                pixel_inc != 1 or not 1 <= row_inc <= 16384):
            continue
        stride = 1600 + row_inc - 1
        if not base or not contains_ram(base, stride * 479 + 1600):
            continue
        colors = []
        for x, y in PROJECTION_SAMPLE_POINTS:
            u, luma, v, _ = read_ram(base + y * stride + x * 2, 4)
            c, d, e = luma - 16, u - 128, v - 128
            colors.append([max(0, min(255, (value + 128) >> 8)) for value in
                           (298 * c + 409 * e, 298 * c - 100 * d - 208 * e, 298 * c + 516 * d)])
        return {'plane': hex(plane), 'base': hex(base), 'stride': stride, 'rgb': colors}
    return None


class GuestVideoRun(WindowedRun):
    pixels = None
    reference_rgb = None
    lcd_mean_error = None
    capture_ddraw = False
    ddraw_sample = None

    def projection_pixels(self):
        if self.capture_ddraw:
            sample = sample_uyvy_overlay(self.display, self.cpu.mem_read, self.contains_ram)
            if sample is not None:
                self.ddraw_sample = sample
                report, frame = self.display.capture_rgb(self.cpu.mem_read, self.contains_ram)
                probe = self.output.with_suffix('.ddraw-scanout.json')
                if not getattr(self, 'ddraw_scanout_probed', False):
                    self.ddraw_scanout_probed = True
                    active, _ = self.display.layout(self.display.active, self.contains_ram)
                    primary = [] if active is None else [int.from_bytes(self.cpu.mem_read(active[0] + y * active[3] + x * 2, 2),
                                                                       'little') for x, y in PROJECTION_SAMPLE_POINTS]
                    probe.write_text(json.dumps(dict(report, primary_rgb565=primary,
                                                     key=self.display.color_key, video=self.display.uyvy,
                                                     control=self.display.reg(0x40), config=self.display.reg(0x44),
                                                     trans_color=self.display.reg(0x54),
                                                     global_alpha=self.display.reg(0x74)), indent=2), encoding='utf-8')
                if report.get('uyvy_planes') and (report['width'], report['height']) == LCD_SIZE:
                    width, height = LCD_SIZE
                    start = len(frame) - width * height * 3
                    return [list(frame[start + (y * width + x) * 3:start + (y * width + x) * 3 + 3])
                            for x, y in PROJECTION_SAMPLE_POINTS]
                return None
        layout, _ = self.display.layout(self.display.active, self.contains_ram)
        if layout is None:
            return None
        base, width, height, stride, _ = layout
        if (width, height) != (800, 480):
            return None
        colors = []
        for x, y in PROJECTION_SAMPLE_POINTS:
            address = base + y * stride + x * 2
            color, = struct.unpack('<H', self.cpu.mem_read(address, 2))
            colors.append(list(RGB565[color]))
        return colors

    def inspect_projection(self):
        self.next_frame_time = monotonic() + 0.2
        uart = self.uart.output
        if any(message in uart for message in (
                b'probe clock setup failed.', b'probe window registration failed.', b'probe window creation failed.',
                b'probe could not start the USB client.', b'probe found no stock foreground owner.',
                b'i30 CE projection window did not receive foreground.')) or (
                b'Projection setup is pending.' in uart and FIRST_FRAME not in uart):
            self.closing.set()
        if FIRST_FRAME not in uart or not self.phone_port.acks:
            return
        self.pixels = self.projection_pixels()
        if self.reference_rgb is not None:
            report, frame = self.display.capture(self.cpu.mem_read, self.contains_ram)
            if not frame or report['uniform'] or (report['width'], report['height']) != LCD_SIZE:
                return
            actual = packed_rgb(read_lcd_image(BytesIO(frame)))
            self.lcd_mean_error = sum(abs(a - b) for a, b in zip(actual, self.reference_rgb)) / len(actual)
            if self.lcd_mean_error <= LCD_RGB_ERROR_LIMIT:
                self.output.with_suffix('.png').write_bytes(frame)
                self.closing.set()
            return
        if self.pixels and all(red > 210 and green < 35 and blue < 35 for red, green, blue in self.pixels):
            self.closing.set()

    def publish_frame(self):
        if self.auto_calibrate and b'created the test window.' not in self.uart.output:
            return super().publish_frame()
        self.inspect_projection()


class NativeMenuVideoRun(GuestVideoRun):
    """Drive the stock MICOM and touch paths in the normal navigation process."""

    consent_tap_sent = False
    menu_requested = False
    menu_retry_at = None
    menu_retried = False
    menu_touch_at = None
    projection_tap_sent = False
    auto_projection = False
    native_menu_touch = (399, 439)

    def recover_usb_link(self, _reason):
        # The virtual test owns cable detach and peer replacement. The viewer's
        # physical recovery would reconnect the old peer with its spent TLS state.
        pass

    def tap(self, x, y):
        for _ in range(12):
            self.pointer.put((x, y, True))
        self.pointer.put((x, y, False))

    def publish_frame(self):
        if FIRST_FRAME in self.uart.output:
            self.inspect_projection()
            return
        WindowedRun.publish_frame(self)
        if not self.consent_tap_sent:
            # The stock disabled button has grey text at these glyph positions.
            point = navigation_consent_point(self.display, self.uart.output)
            if point is not None:
                self.tap(*point)
                self.consent_tap_sent = True
        if self.navigation_ready and not self.menu_requested:
            # The NAVIMENU hard key still brings the stock map forward in the
            # boot-auto path; only the projection launcher touch is omitted.
            self.menu_requested = True
            self.menu_button.set()
        if not self.auto_projection and self.menu_requested and not self.projection_tap_sent:
            now = monotonic()
            if b'CShotMngr::CreateShot(24)' in self.uart.output:
                if self.menu_touch_at is None:
                    self.menu_touch_at = now + 2
            elif NAVIGATION_MENU_ACK in self.uart.output and not self.menu_retried:
                if self.menu_retry_at is None:
                    self.menu_retry_at = now + 8
                elif now >= self.menu_retry_at:
                    # The first NAVIMENU key can finish bringing the stock map forward.
                    self.menu_button.set()
                    self.menu_retried = True
            if self.menu_touch_at is not None and now >= self.menu_touch_at:
                self.tap(*self.native_menu_touch)
                self.projection_tap_sent = True


class NativeAutoRun(NativeMenuVideoRun):
    """Verify guest USB boot-auto without sending the projection menu touch."""

    auto_projection = True


class NativeOutStallRun(NativeMenuVideoRun):
    """Withhold guest bulk OUT IRQs after a valid projected frame."""

    fault_injected = False
    out_irq_withheld = False
    map_returned = False
    fault_uart_offset = None

    def inspect_projection(self):
        self.next_frame_time = monotonic() + 0.2
        phone = self.phone_port
        if not self.fault_injected:
            colors = self.projection_pixels()
            if not phone.acks or not colors or not all(r > 210 and g < 35 and b < 35 for r, g, b in colors):
                return
            self.pixels = colors
            interrupt = phone.controller.interrupt

            def withhold_out(reg, bits):
                if reg == INTRTX and bits & ~1:
                    self.out_irq_withheld = True
                    return
                interrupt(reg, bits)

            phone.controller.interrupt = withhold_out
            self.fault_uart_offset = len(self.uart.output)
            phone.send(11, b'\x08\x7b')  # The reply needs a TLS bulk OUT transaction.
            self.fault_injected = True
        elif b'event=projection_usb_out_stall_window_hidden' in self.uart.output[self.fault_uart_offset:]:
            colors = self.projection_pixels()
            if colors and colors != self.pixels:
                self.map_returned = True
                self.closing.set()
        elif DISPLAY_RELEASED in self.uart.output[self.fault_uart_offset:]:
            # A normal USB idle timeout does not exercise the UI watchdog.
            self.closing.set()


class NativePeerStopRun(NativeMenuVideoRun):
    """A projected phone ends video without sending GOODBYE or unplugging."""

    stop_offset = None
    map_returned = False
    usb_callback_returned = False

    def inspect_projection(self):
        self.next_frame_time = monotonic() + 0.2
        if self.stop_offset is None:
            colors = self.projection_pixels()
            if not self.phone_port.acks or not colors or not all(r > 210 and g < 35 and b < 35 for r, g, b in colors):
                return
            self.pixels = colors
            self.stop_offset = len(self.uart.output)
            self.phone_port.send(0x8002, channel=VIDEO_CHANNEL)
            return
        trace = self.uart.output[self.stop_offset:]
        colors = self.projection_pixels()
        if b'event=projection_peer_ended_map_return' in trace and colors and colors != self.pixels:
            self.map_returned = True
        if b'event=usb_device_attach_return' in trace:
            self.usb_callback_returned = True
        if self.map_returned and self.usb_callback_returned:
            self.closing.set()


class NativeRecoveryRun(NativeMenuVideoRun):
    """Keep the OEM UI running while a disposable image blocks projection."""

    observed_after_tap = False

    def publish_frame(self):
        super().publish_frame()
        if self.projection_tap_sent and monotonic() >= self.menu_touch_at + 5:
            self.observed_after_tap = True
            self.closing.set()


class NativeFailureRun(NativeMenuVideoRun):
    failure_at = None
    failure_screen = False

    def publish_frame(self):
        super().publish_frame()
        if DISPLAY_RELEASED not in self.uart.output:
            return
        if self.failure_at is None:
            self.failure_at = monotonic() + 2
        if monotonic() >= self.failure_at:
            _, frame = self.display.capture(self.cpu.mem_read, self.contains_ram)
            if frame:
                self.output.with_suffix('.png').write_bytes(frame)
                self.failure_screen = True
                self.closing.set()


class ReplugNativeMenuRun(NativeMenuVideoRun):
    detach_offset = None
    attach_offset = None
    attach_at = None
    replug_pixels = None

    def inspect_projection(self):
        self.next_frame_time = monotonic() + 0.2
        uart = self.uart.output
        if self.detach_offset is None:
            colors = self.projection_pixels()
            if self.phone_port.acks and FIRST_FRAME in uart:
                # Native projection remains above the stock map, so the active
                # scanout can stay on the stock layer. Trigger detach from the
                # protocol frame marker and ACK instead of a sampled pixel.
                self.pixels = colors or []
                self.detach_offset = len(uart)
                self.phone_port.controller.set_cable(False)
            return
        if self.attach_offset is None:
            if DISPLAY_RELEASED not in uart[self.detach_offset:]:
                return
            if self.attach_at is None:
                self.attach_at = monotonic() + 3
                return
            if monotonic() < self.attach_at:
                return
            self.attach_offset = len(uart)
            controller = self.phone_port.controller
            self.phone_port = VirtualPhone(
                self.phone_port.context, test_picture((145, 54, 34)), close_after_frame=False,
                ui_config_experiment=self.phone_port.ui_config_experiment,
                ui_config_discovery=self.phone_port.ui_config_discovery)
            self.phone_port.controller = controller
            controller.transport = self.phone_port
            self.phone_port.reconnect()
            return
        if FIRST_FRAME in uart[self.attach_offset:] and self.phone_port.acks:
            colors = self.projection_pixels()
            self.replug_pixels = colors or []
            self.closing.set()


class ReplugNativeAutoRun(ReplugNativeMenuRun):
    auto_projection = True


class NativeIntegrationRun(NativeMenuVideoRun):
    """Use actual guest touch sampling, a changing stream and USB re-enumeration."""

    startup_error = None
    expect_manual_return = False

    def __init__(self, *args, cycles, camera, restore_map, reopen=False, soak_seconds=0, min_free_bytes=0,
                 detach_in_reverse=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.cycles = cycles
        self.camera = camera
        self.restore_map = restore_map
        self.reopen = reopen
        self.manual_closed = self.manual_reopened = False
        self.manual_reopen_av = None
        self.map_returned = False
        self.map_offset = None
        self.map_activity = []
        self.completed = []
        self.soak_seconds = soak_seconds
        self.soak_started = None
        self.soak_finished = None
        self.min_free_bytes = min_free_bytes
        self.next_disk_check = 0.0
        self.disk_reserve_reached = False
        self.next_resources = 0
        self.host_process = None
        if soak_seconds:
            # Soak keeps byte offsets for detach and stock UI evidence. The
            # ordinary diagnostic file continues to rotate independently.
            self.uart.trace_limit = 64 * 1024 * 1024
            try:
                from psutil import Process
            except ImportError:
                pass
            else:
                self.host_process = Process()
        self.stage = 'frame'
        self.stream_start = None
        self.detached_at = None
        self.detach_deadline = None
        self.restore_at = None
        self.camera_sent_tick = None
        self.camera_clear_tick = None
        self.camera_focus_tick = None
        self.camera_resumed_tick = None
        self.camera_projection_tick = None
        self.camera_return_acks = None
        self.camera_touch_count = None
        self.camera_touch_suppressed = None
        self.camera_error = None
        self.camera_capture_start = 0
        self.detach_in_reverse = detach_in_reverse
        self.reverse_held_on_detach = False
        self.reverse_reattach_tick = None
        self.reverse_reattach_version = False
        self.red = self.green = None
        self.pending_contact = None
        self.phone_port.on_touch = self.log_touch

    def service_usb_test(self):
        now = monotonic()
        if self.min_free_bytes and now >= self.next_disk_check:
            self.next_disk_check = now + 5
            free = shutil.disk_usage(self.output.parent).free
            if free < self.min_free_bytes:
                self.disk_reserve_reached = True
                self.log_milestone('disk-reserve-reached', free_bytes=free)
                self.closing.set()
                return
        super().service_usb_test()
        if ((self.stage == 'detached' or self.stage.startswith('map-')) and
                not self.closing.is_set() and monotonic() >= self.next_frame_time):
            self.inspect_projection()

    def service_panel(self):
        activity = super().service_panel()
        if not self.idle_blocked:
            return activity
        stage = self.stage
        self.service_usb_test()
        return activity or self.stage != stage

    def log_touch(self, event):
        with self.output.with_suffix('.touch.jsonl').open('a', encoding='utf-8') as log:
            print(json.dumps({'session': len(self.completed) + 1, **event}), file=log)

    def log_milestone(self, stage, **evidence):
        with self.output.with_suffix('.progress.jsonl').open('a', encoding='utf-8') as log:
            print(json.dumps({'stage': stage, 'guest_ticks': self.clock_ticks(), **evidence}), file=log)

    def sample_map_activity(self, stage):
        renderer = self.stock_renderer
        self.map_activity.append({
            'stage': stage,
            'guest_ticks': self.clock_ticks(),
            'host_wall_seconds': round(monotonic() - self.boot_started, 3),
            'guest_map_swaps': renderer.swaps,
            'emulated_map_plane_copies': renderer.map_copies,
        })

    def publish_frame(self):
        phone = self.phone_port
        if self.stage in ('frame', 'map-reopen-frame') and phone.version and not phone.tls.ready:
            recent = self.uart.output[-4096:]
            for marker, reason in (
                    (b'i30 CE TLS guest UTC unavailable or invalid.', 'guest-utc-unavailable'),
                    (b'i30 CE TLS trust CA missing, unreadable or invalid.', 'guest-trust-ca-invalid')):
                if marker in recent:
                    self.startup_error = reason
                    self.log_milestone('projection-startup-failed', reason=reason)
                    self.closing.set()
                    return
        if (isinstance(phone, GearheadStartupPhone) and phone.focus_wait_started is not None and
                not phone.video_started and monotonic() - phone.focus_wait_started >= 8):
            self.log_milestone('focus-wait-without-video', bulk_in_pending=bool(phone.controller.pending_reads))
            self.closing.set()
            return
        if self.navigation_ready and not self.map_activity:
            self.sample_map_activity('stock-ready')
        super().publish_frame()

    def contact(self, points):
        self.phone_port.video_paused = True
        self.pending_contact = points
        self.queue_contact()

    def queue_contact(self):
        phone = self.phone_port
        if self.pending_contact is None or (phone.focus == 1 and phone.in_flight is not None):
            return
        # Let the last decode finish before delivering the synthetic finger
        # samples. A stalled virtual IRQ can otherwise split one gesture.
        for x, y, samples in self.pending_contact:
            for _ in range(samples):
                self.pointer.put((x, y, True))
        self.pointer.put((x, y, False))
        self.pending_contact = None

    def submit_input(self, sample, ticks):
        super().submit_input(sample, ticks)
        phone = self.phone_port
        if (sample != NAVIGATION_MENU_PACKET and not sample[2] and
                phone.video_paused and self.pending_contact is None):
            phone.next_tick = max(phone.next_tick, ticks + 3 * TOUCH_SAMPLE_TICKS)
            phone.video_paused = False

    gestures = (
        ((400, 240, 10),),
        ((701, 430, 34),),
        ((75, 75, 8), (250, 170, 8), (550, 350, 8), (735, 430, 8)),
        ((5, 5, 10),),
        ((794, 474, 10),),
    )

    @staticmethod
    def at_point(event, point, tolerance=3):
        return abs(event['x'] - point[0]) <= tolerance and abs(event['y'] - point[1]) <= tolerance

    def queue_next_gesture(self):
        gestures = self.gestures[:1] if self.completed else self.gestures
        index = self.gesture_index
        if index >= len(gestures):
            return
        phone = self.phone_port
        # Keep frame feedback on the first tap and give longer gestures a
        # separate timing budget after the initial frame burst.
        if index and phone.acks < phone.frames:
            return
        releases = [event for event in phone.touches if event['action'] == 1]
        if len(releases) != index or (index and not self.at_point(releases[-1], gestures[index - 1][-1])):
            return
        self.contact(gestures[index])
        self.gesture_index += 1

    @classmethod
    def touches_valid(cls, touches, first):
        gestures = cls.gestures if first else cls.gestures[:1]
        index, start, moves = 0, None, []
        for event in touches:
            if index == len(gestures):
                return False
            points = gestures[index]
            action = event['action']
            if action == 0 and start is None and cls.at_point(event, points[0]):
                start, moves = event, []
            elif action == 2 and start is not None:
                moves.append(event)
            elif action == 1 and start is not None and cls.at_point(event, points[-1]):
                if index == 1 and event['timestamp_us'] - start['timestamp_us'] < 500_000:
                    return False
                if len(points) > 1 and (len(moves) < 2 or
                        not any(cls.at_point(move, points[-2], tolerance=12) for move in moves)):
                    return False
                start = None
                index += 1
            else:
                return False
        return index == len(gestures)

    def capture_evidence(self, suffix):
        _, image = self.display.capture(self.cpu.mem_read, self.contains_ram)
        if image:
            self.output.with_name(f'{self.output.name}-{suffix}').with_suffix('.png').write_bytes(image)

    def replace_phone(self, *, attach):
        old = self.phone_port
        if isinstance(old, GearheadStartupPhone):
            route = old.audio_route
            hz = None if old.pcm_hz is None else 400 + 100 * len(self.completed)
            phone = GearheadStartupPhone(old.context, 12, old.fps, old.startup, old.av_mode, route, hz)
        else:
            phone = StreamingPhone(old.context, min(old.frames, 4), old.fps)
        phone.ui_config_experiment = old.ui_config_experiment
        phone.ui_config_discovery = old.ui_config_discovery
        phone.clock, phone.on_touch = self.clock_ticks, self.log_touch
        phone.controller = old.controller
        phone.controller.transport = self.phone_port = phone
        if attach:
            phone.reconnect()

    def detach_finished(self):
        serial = self.uart.output[self.detached_at:]
        detached = (b'USB Driver STATUS Detach!!!' in serial or
                    b'EXT_USB_PortChange(No MassStroage)' in serial and b'SetWaitingStatus g_bAttach' in serial)
        if self.expect_manual_return and (MANUAL_DESTROYED not in serial or LISTENER_STOPPED not in serial):
            return False
        return not self.phone_port.controller.connected and DISPLAY_RELEASED in serial and detached

    def inspect_projection(self):
        now = monotonic()
        self.next_frame_time = now + 0.15
        uart = self.uart.output
        phone = self.phone_port
        ticks = self.clock_ticks()
        self.queue_contact()
        if self.soak_started is not None and self.soak_seconds and now >= self.next_resources:
            self.next_resources = now + 60
            resource = {
                'wall_seconds': round(now - self.soak_started, 3),
                'acks': phone.acks,
                'session': len(self.completed) + (self.stage != 'detached'),
                'host_uart_retained_bytes': len(self.uart.output),
                'host_mmc_overlay_sectors': len(self.card.overlay),
                **sample_free_pages(self),
            }
            if self.host_process is not None:
                memory = self.host_process.memory_info()
                resource['host_rss_bytes'] = memory.rss
                if hasattr(memory, 'private'):
                    resource['host_private_bytes'] = memory.private
                count_handles = getattr(self.host_process, 'num_handles', None)
                resource['host_handles'] = count_handles() if count_handles else self.host_process.num_fds()
                resource['host_threads'] = self.host_process.num_threads()
            self.log_milestone('soak-sample', **resource)
        if self.stage == 'map-button' and monotonic() >= self.restore_at:
            self.map_offset = len(uart)
            if (b'i30 automatic guest projection started;' in uart or
                    b'event=projection_usb_out_stall_window_hidden' in uart[self.detached_at:]):
                # An automatic popup or the OUT watchdog already returned the display.
                self.micom.reply(NAVIGATION_MENU_PACKET)
                self.stage = 'map-menu'
            else:
                self.tap(400, 345)
                self.stage = 'map-close'
        elif self.stage == 'map-close' and LISTENER_STOPPED in uart[self.map_offset:]:
            self.manual_closed = True
            self.log_milestone('manual-close')
            self.map_offset = len(uart)
            self.micom.reply(NAVIGATION_MENU_PACKET)
            self.stage = 'map-menu'
        elif self.stage == 'map-menu' and NAVIGATION_MENU_ACK in uart[self.map_offset:]:
            if self.expect_manual_return and len(self.completed) < self.cycles:
                self.stage = 'map-cycle-launch'
                self.restore_at = now + 2
                return
            self.map_returned = True
            self.stage = 'map-restored'
            self.log_milestone('stock-menu-after-close')
            self.sample_map_activity('stock-menu-after-close')
            self.capture_evidence('restored-stock')
            if self.reopen:
                self.stage = 'map-reopen-menu'
                self.restore_at = monotonic() + 2
            else:
                self.closing.set()
        elif self.stage in ('map-reopen-menu', 'map-cycle-launch') and now >= self.restore_at:
            # The guest's listener-ready marker triggers attachment.
            self.replace_phone(attach=False)
            self.tap(*self.native_menu_touch)
            self.restore_at = None
            self.stage = 'frame' if self.stage == 'map-cycle-launch' else 'map-reopen-frame'
            return
        elif self.stage == 'map-reopen-frame' and phone.tls.ready and phone.acks:
            pixels = self.projection_pixels()
            if pixels and all(r > 210 and g < 35 and b < 35 for r, g, b in pixels):
                if isinstance(phone, GearheadStartupPhone) and phone.awaiting_pcm():
                    return
                self.manual_reopened = True
                self.manual_reopen_av = gearhead_av_passed(phone)
                self.stage = 'map-reopened'
                evidence = {}
                if isinstance(phone, GearheadStartupPhone) and phone.pcm_hz is not None:
                    evidence = {'pcm_remaining': phone.pcm_remaining, 'pcm_session': phone.pcm_session,
                                'pcm_stopped': phone.pcm_stopped, 'pcm_last_ack_tick': phone.pcm_last_ack_tick}
                self.log_milestone('manual-reopen-frame', acks=phone.acks, **evidence)
                self.capture_evidence('manual-reopened')
                self.detached_at = len(uart)
                phone.controller.set_cable(False)
                if self.expect_manual_return:
                    self.stage = 'map-final-detach'
                else:
                    self.closing.set()
        elif self.stage == 'map-final-detach' and self.detach_finished():
            self.log_milestone('manual-reopen-destroyed')
            self.stage = 'map-reopened'
            self.closing.set()
        if self.stage.startswith('map-'):
            return
        if self.stage == 'quiesce':
            if (phone.pongs < phone.pings_sent or phone.outgoing) and now < self.detach_deadline:
                return
            self.log_milestone('usb-detach', pings=phone.pings_sent, pongs=phone.pongs)
            self.detached_at = len(uart)
            phone.controller.set_cable(False)
            self.stage = 'detached'
            return
        if self.stage == 'detached':
            if not self.detach_finished():
                return
            if self.restore_at is None:
                self.completed[-1]['display_released'] = True
                self.sample_map_activity('display-released')
                self.log_milestone('display-released', session=len(self.completed))
                if self.expect_manual_return:
                    # No tap on the old AA panel. Require teardown before the stock menu key.
                    self.completed[-1]['manual_session_destroyed'] = True
                    self.manual_closed = True
                    self.log_milestone('manual-session-destroyed', session=len(self.completed))
                    self.map_offset = len(uart)
                    self.micom.reply(NAVIGATION_MENU_PACKET)
                    self.stage = 'map-menu'
                    return
                if len(self.completed) == self.cycles:
                    if self.restore_map:
                        self.stage = 'map-button'
                        self.restore_at = monotonic() + 1.5
                    else:
                        self.closing.set()
                    return
                self.restore_at = monotonic() + 3
            if monotonic() < self.restore_at:
                return
            self.replace_phone(attach=True)
            self.restore_at = None
            if self.reverse_held_on_detach:
                self.reverse_reattach_tick = ticks
                self.stage = 'reverse-reattach'
                self.log_milestone('usb-reattach-in-reverse', frames=self.rear_camera.frames)
            else:
                self.stage = 'frame'
            return
        if self.stage == 'reverse-reattach':
            if not phone.version and ticks - self.reverse_reattach_tick < 15 * GUEST_TICKS_PER_SECOND:
                return
            self.reverse_reattach_version = bool(phone.version)
            self.micom.report_rear_view(False)
            self.reverse_held_on_detach = False
            self.stage = 'frame'
            self.log_milestone('reverse-cleared-after-reattach', version=self.reverse_reattach_version)
            return
        pixels = self.projection_pixels()
        camera_cycle = self.camera and (self.soak_seconds or not self.completed)
        if self.stage == 'frame' and phone.acks and pixels and all(r > 210 and g < 35 and b < 35 for r, g, b in pixels):
            self.red = pixels
            self.stream_start = process_time(), self.clock_ticks(), monotonic()
            if self.soak_started is None:
                self.soak_started = self.stream_start[2]
            self.gesture_start = ticks
            self.sample_map_activity('projection-first-frame')
            self.log_milestone('first-frame', session=len(self.completed) + 1)
            if not self.completed:
                self.capture_evidence('before-touch')
            self.gesture_index = 0
            self.queue_next_gesture()
            self.stage = 'touch'
        elif self.stage == 'touch':
            trying_hold = not self.completed and self.gesture_index == 1
            self.queue_next_gesture()
            if trying_hold and self.gesture_index == 2:
                self.gesture_start = ticks
            feedback = phone.feedback_frame is not None and phone.acks >= phone.feedback_frame
            if feedback and not self.green and pixels and all(r < 35 and g > 210 and b < 35 for r, g, b in pixels):
                self.green = pixels
                self.log_milestone('touch-feedback', session=len(self.completed) + 1, frame=phone.feedback_frame)
                if not self.completed:
                    self.capture_evidence('after-touch')
            cases_valid = self.green and self.touches_valid(phone.touches, not self.completed)
            waiting_frames = trying_hold and phone.acks < phone.frames
            if not cases_valid and (waiting_frames or ticks - self.gesture_start < 30 * GUEST_TICKS_PER_SECOND):
                return
            # Exercise STOP/START before changing display ownership. The
            # shorter reconnect gesture can finish while PCM is still queued.
            if isinstance(phone, GearheadStartupPhone) and phone.awaiting_pcm():
                return
            if camera_cycle and self.green:
                self.camera_touch_suppressed = False
                self.camera_focus_tick = None
                self.camera_clear_tick = None
                self.camera_resumed_tick = None
                self.camera_projection_tick = None
                self.camera_sent_tick = ticks
                if self.rear_camera is not None:
                    self.camera_capture_start = self.rear_camera.frames
                self.micom.report_rear_view(True)
                self.stage = 'camera'
            else:
                self.stage = 'drain'
        elif self.stage == 'camera' and phone.focus == 2:
            self.camera_focus_tick = ticks
            self.log_milestone('camera-preempted')
            self.camera_touch_count = len(phone.touches)
            self.contact(((600, 260, 6),))
            self.stage = 'camera-hold'
        elif self.stage == 'camera' and ticks - self.camera_sent_tick >= 10 * GUEST_TICKS_PER_SECOND:
            self.camera_error = 'No native focus response to virtual reverse gear'
            self.micom.report_rear_view(False)
            self.stage = 'drain'
        elif (self.stage == 'camera-hold' and not phone.video_paused and
              ticks - self.camera_focus_tick >= (3 * GUEST_TICKS_PER_SECOND if self.rear_camera is not None
                                                  else GUEST_TICKS_PER_SECOND // 2) and
              (self.rear_camera is None or self.rear_camera.frames > self.camera_capture_start)):
            self.camera_touch_suppressed = self.camera_touch_count == len(phone.touches)
            if self.rear_camera is not None:
                self.capture_evidence(f'rear-camera-{len(self.completed) + 1}')
                self.log_milestone('camera-capture-written', frames=self.rear_camera.frames - self.camera_capture_start,
                                   video_planes=self.display.uyvy, frame_dma=self.rear_camera.last_dma)
            if self.detach_in_reverse and not self.completed:
                self.reverse_held_on_detach = True
                phone.frames = phone.sent
                self.stage = 'drain'
                self.log_milestone('reverse-held-for-detach', frames=self.rear_camera.frames)
                return
            phone.frames = max(phone.frames, phone.sent + 2)
            self.camera_clear_tick = ticks
            self.camera_return_acks = phone.acks
            self.micom.report_rear_view(False)
            self.stage = 'camera-return'
        elif self.stage == 'camera-hold' and ticks - self.camera_focus_tick >= 10 * GUEST_TICKS_PER_SECOND:
            self.camera_error = ('Stock camera did not start capture' if self.rear_camera is not None and
                                 self.rear_camera.frames <= self.camera_capture_start
                                 else 'Virtual touch did not complete while reverse gear was active')
            self.closing.set()
        elif self.stage == 'camera-return' and phone.focus == 1:
            self.camera_resumed_tick = ticks
            phone.after_reverse = True
            self.camera_return_acks = phone.sent
            phone.frames = max(phone.frames, phone.sent + 2)
            self.log_milestone('camera-returned', touch_suppressed=self.camera_touch_suppressed)
            self.stage = 'drain'
        elif self.stage == 'camera-return' and ticks - self.camera_focus_tick >= 12 * GUEST_TICKS_PER_SECOND:
            self.camera_error = 'Projection did not regain focus after virtual reverse gear ended'
            self.closing.set()
        if (camera_cycle and self.stage == 'drain' and self.camera_resumed_tick is not None and
                self.camera_projection_tick is None and phone.acks > self.camera_return_acks and
                pixels and all(r < 35 and g < 35 and b > 210 for r, g, b in pixels)):
            self.camera_projection_tick = ticks
            self.log_milestone('camera-projection-visible', acks=phone.acks)
        if (camera_cycle and self.stage == 'drain' and self.camera_resumed_tick is not None and
                self.camera_projection_tick is None and not self.reverse_held_on_detach):
            if ticks - self.camera_resumed_tick >= 12 * GUEST_TICKS_PER_SECOND:
                self.camera_error = 'Focus recovered but the LCD did not show a new projection frame'
                self.closing.set()
            elif phone.sent < self.camera_return_acks + 12:
                phone.frames = max(phone.frames, phone.sent + 1)
            return
        if self.soak_seconds and self.stage == 'drain' and not self.reverse_held_on_detach:
            deadline = self.soak_started + self.soak_seconds * (len(self.completed) + 1) / self.cycles
            if monotonic() < deadline:
                phone.frames = max(phone.frames, phone.sent + 2)
                return
        if self.stage == 'drain' and phone.acks == phone.frames:
            if isinstance(phone, GearheadStartupPhone) and phone.awaiting_pcm():
                return
            started_cpu, started_guest, started_wall = self.stream_start
            self.completed.append({
                'version': phone.version, 'mutual_tls': phone.tls.ready, 'video_service': phone.discovery,
                'input_bound': phone.input_bound, 'frames_sent': phone.sent, 'frames_acked': phone.acks,
                'feedback_frame': phone.feedback_frame, 'before_rgb': self.red, 'after_rgb': self.green,
                'touches': phone.touches, 'frame_timing': phone.timing, 'focus': phone.focus_history,
                'touch_cases_passed': self.touches_valid(phone.touches, not self.completed),
                'camera_resumed': self.camera_projection_tick is not None and self.camera_touch_suppressed,
                'detached_in_reverse': self.reverse_held_on_detach and self.camera_touch_suppressed,
                **({
                    'camera_preempt_ms': guest_elapsed_ms(self.camera_sent_tick, self.camera_focus_tick),
                    'camera_return_focus_ms': guest_elapsed_ms(self.camera_clear_tick, self.camera_resumed_tick),
                    'camera_return_projection_ms': guest_elapsed_ms(self.camera_clear_tick, self.camera_projection_tick),
                } if camera_cycle else {}),
                'gearhead_av_passed': gearhead_av_passed(phone),
                'pcm_hz': phone.pcm_hz if isinstance(phone, GearheadStartupPhone) else None,
                'stream_guest_seconds': (self.clock_ticks() - started_guest) / GUEST_TICKS_PER_SECOND,
                'stream_wall_seconds': round(monotonic() - started_wall, 3),
                'stream_host_cpu_seconds': round(process_time() - started_cpu, 3),
            })
            self.green = None
            self.log_milestone('stream-drained', session=len(self.completed), frames=phone.acks)
            if len(self.completed) == self.cycles and self.soak_started is not None:
                self.soak_finished = now
            self.sample_map_activity('stream-drained')
            # Keep the first peer's TLS and timing evidence, but release x264's
            # host threads as soon as its last submitted frame is acknowledged.
            phone.encoder = None
            phone.quiescing = True
            self.detach_deadline = now + 3
            self.stage = 'quiesce'


def microphone_passed(phone):
    """Legacy open/close checks do not establish PCM delivery."""
    if phone.av_mode not in ('microphone', 'both', 'mic-pcm'):
        return True
    return (phone.mic_status == 0 and phone.mic_closed and
            (phone.av_mode != 'mic-pcm' or phone.mic_blocks >= 3))


def gearhead_av_passed(phone):
    if not isinstance(phone, GearheadStartupPhone):
        return None
    playback = (phone.av_mode not in ('playback', 'both') or
                (phone.playback_restart_ack and (phone.pcm_hz is None or phone.pcm_stopped)))
    microphone = microphone_passed(phone)
    return bool(phone.video_started and playback and microphone)


def load_ce_candidate(folder):
    """Accept only a current, ROM-audited CE build for the disposable test image."""
    manifest = json.loads((folder / 'abi.json').read_text(encoding='utf-8'))
    exports = rom_exports()
    result = {}
    for name in ('i30aa.exe', 'i30nav.dll', 'i30usb.dll'):
        binary = folder / name
        data = binary.read_bytes()
        expected = manifest[name]
        if (sha256(data).hexdigest() != expected['sha256'] or
                inspect_ce_pe(binary, exports)['imports'] != expected['imports']):
            raise ValueError(f'CE candidate failed hash or ROM import verification: {name}')
        result[name] = data
    return result


def verify_display_publishers(files, manifest):
    expected = manifest.get('stock_display_sha256')
    if not isinstance(expected, dict) or expected.keys() != DISPLAY_HASHES.keys():
        raise ValueError('Native navigation requires a manifest for both stock display publishers')
    for name, original in DISPLAY_HASHES.items():
        path = AV_PATH + name
        if (not files.isfile(path) or expected[name] == original or
                sha256(files.readbytes(path)).hexdigest() != expected[name]):
            raise ValueError(f'Native navigation display publisher mismatch: {name}')


ACCELERATION_MARKERS = {'software': b'S', 'neon': b'N', 'directdraw': b'D', 'dsp': b'X'}


def bench_settings(disk, staging, route, field_log, neon_bgra=False, acceleration=None):
    """Seed changed DiskA3 sectors in the volatile MMC overlay."""
    if route is None and not field_log and not neon_bgra and acceleration is None:
        return {}
    with disk.open('rb') as stream:
        mbr = stream.read(512)
    start, count = struct.unpack_from('<II', mbr, 454 + 2 * 16)
    if mbr[510:] != b'\x55\xaa' or not start or not count or (start + count) * 512 > disk.stat().st_size:
        raise ValueError('The audio preference requires a complete DiskA3 image')
    markers = {}
    if route:
        markers['/i30-aa-usb-audio.opt'] = route == 'aa-usb'
    if field_log:
        markers['/i30-aa-diagnostics.opt'] = True
    if neon_bgra:
        markers['/i30-aa-neon-bgra.opt'] = True
    with PyFatFS(str(disk), offset=start * 512, read_only=True) as fs:
        changes = {name: b'' if wanted else None for name, wanted in markers.items() if fs.isfile(name) != wanted}
        if acceleration is not None:
            path = '/i30-aa-accel.opt'
            selection = ACCELERATION_MARKERS[acceleration]
            if not fs.isfile(path) or fs.readbytes(path) != selection:
                changes[path] = selection
    if not changes:
        return {}
    copy = staging / 'settings-seed.img'
    with disk.open('rb') as source, copy.open('xb') as volume:
        source.seek(start * 512)
        for offset in range(0, count, 2048):
            size = min(count - offset, 2048) * 512
            block = source.read(size)
            if len(block) != size:
                raise ValueError('DiskA3 image ended during the bench settings copy')
            volume.write(block)
    with PyFatFS(str(copy), preserve_case=True) as fs:
        for name, content in changes.items():
            if fs.isfile(name):
                fs.remove(name)
            if content is not None:
                fs.writebytes(name, content)
    sectors = {}
    with disk.open('rb') as source, copy.open('rb') as volume:
        source.seek(start * 512)
        for index in range(count):
            base, changed = source.read(512), volume.read(512)
            if len(base) != 512 or len(changed) != 512:
                raise ValueError('DiskA3 image ended during the bench settings comparison')
            if base != changed:
                sectors[DISK_START_LBA + start + index] = changed
    return sectors


def read_field_log(disk, card, staging):
    disk.seek(454 + 2 * 16)
    start, count = struct.unpack('<II', disk.read(8))
    disk.seek(start * 512)
    partition = staging / 'settings-partition.img'
    with partition.open('wb') as copy:
        for sector in range(start, start + count):
            data = disk.read(512)
            copy.write(card.overlay.get(DISK_START_LBA + sector, data))
    path = '/i30-aa-diagnostics.log'
    with PyFatFS(str(partition), preserve_case=True, read_only=True) as fs:
        return fs.readbytes(path) if fs.isfile(path) else b''


def verify(args):
    args.output.mkdir(parents=True, exist_ok=True)
    progress_path = args.output / 'virtual-phone.progress.jsonl'
    with progress_path.open('a', encoding='utf-8') as log:
        print(json.dumps({'stage': 'harness-started', 'host_monotonic': monotonic()}), file=log)
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    native_navigation = args.native_menu or args.native_auto
    if native_navigation:
        verify_stock(NAVIGATION, native_navigation.read_bytes())
        with PyFatFS(str(args.image), offset=PARTITION_OFFSET, read_only=True) as files:
            verify_display_publishers(files, manifest)
    candidate = load_ce_candidate(args.ce_build) if args.ce_build else {}
    if args.ce_ddraw_provider:
        from build_ce_sdk_probes import audit
        from inspect_ce_pe import ROM_EVIDENCE

        provider = args.ce_ddraw_provider / 'i30ddraw.dll'
        manifest_provider = json.loads((args.ce_ddraw_provider / 'abi.json').read_text(encoding='utf-8'))
        audited = audit(provider, 'ddraw-output', ROM_EVIDENCE)
        data = provider.read_bytes()
        if audited != manifest_provider['ddraw-output'] or sha256(data).hexdigest() != audited['sha256']:
            raise ValueError('DirectDraw provider differs from the ROM-audited SDK build')
        candidate[provider.name] = data
    image = read_lcd_image(str(args.frame_image)) if args.frame_image else None
    kernel.VIRTUAL_CPU_UNITS_PER_SECOND = round(args.boot_clock_mhz * 1_000_000)
    with (TemporaryDirectory(prefix='gd13my-virtual-phone-', dir=args.output.parent) as staging,
          test_identity(args.openssl) as (cert, key, ctx)):
        staging = Path(staging)
        client_cert, client_key = cert, key
        if args.client_identity:
            client_cert = args.client_identity / 'i30-aare-client.pem'
            client_key = args.client_identity / 'i30-aare-client-key.pem'
            first_cert, end_marker, _ = client_cert.read_text(encoding='ascii').partition('-----END CERTIFICATE-----')
            leaf_pem = first_cert + end_marker
            expected_leaf = ssl.PEM_cert_to_DER_cert(leaf_pem)
            # Enroll the exact client leaf on the simulated phone. The guest
            # continues to authenticate the independent test phone CA and pin.
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_2
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
            ctx.load_verify_locations(cadata=leaf_pem)
            ctx.load_cert_chain(cert, key)
        patch = staging / 'virtual-phone.img'
        shutil.copyfile(args.image, patch)
        startup = None if native_navigation else build_probe(
            args.compiler, staging, args.lcd_bench, args.owned_window, args.calibrate, args.audio_query)
        with PyFatFS(str(patch), offset=PARTITION_OFFSET, preserve_case=True) as files:
            if startup is not None:
                files.remove('/Application/uComH_New.exe')
                files.writebytes('/Application/uComH_New.exe', startup)
            navi = '/Application/NAVI/'
            for name, data in candidate.items():
                if name != 'i30ddraw.dll' or files.exists(navi + name):
                    files.remove(navi + name)
                files.writebytes(navi + name, data)
            clear_virtual_phone_inputs(files, navi)
            if not args.stock_ui:
                files.writebytes(navi + 'i30-aare.opt', b'1\n')
            if args.startup_fault == 'missing-usb':
                files.remove(navi + 'i30usb.dll')
            elif args.startup_fault == 'safe-mode':
                files.writebytes('/i30-aa-safe.opt', b'1\n')
            if args.auto_preferences:
                for option, filename in (('usb', 'i30auto.opt'), ('boot', 'i30boot.opt')):
                    path = '/' + filename
                    if files.exists(path):
                        files.remove(path)
                    if args.auto_preferences in (option, 'both'):
                        files.writebytes(path, b'1\n')
            files.writebytes(navi + 'i30-aare-ca.pem', cert.read_bytes())
            files.writebytes(navi + 'i30-aare-client.pem', client_cert.read_bytes())
            files.writebytes(navi + 'i30-aare-client-key.pem', client_key.read_bytes())
            cert_der = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding='ascii'))
            files.writebytes(navi + 'i30-aare-peer-sha256.txt',
                             sha256(cert_der).hexdigest().encode('ascii') + b'\r\n')
        with progress_path.open('a', encoding='utf-8') as log:
            print(json.dumps({'stage': 'virtual-phone-image-ready', 'host_monotonic': monotonic()}), file=log)
        phone = (GearheadStartupPhone(ctx, args.stream_frames, args.fps, args.gearhead_startup,
                                      args.gearhead_av, args.audio_route, 400 if args.capture_guest_pcm else None)
                 if args.gearhead_startup else StreamingPhone(ctx, args.stream_frames, args.fps) if args.stream_frames else
                 VirtualPhone(ctx, test_picture(frame=image), close_after_frame=not native_navigation,
                              interleave_control=args.interleave_control,
                              ui_config_experiment=args.ui_config_experiment,
                              ui_config_discovery=args.ui_config_discovery))
        if args.stream_frames:
            phone.ui_config_experiment = args.ui_config_experiment
            phone.ui_config_discovery = args.ui_config_discovery
        phone.drop_after_discovery = args.drop_after_discovery
        settings = bench_settings(args.disk, staging, args.audio_route, args.field_log, args.neon_bgra, args.acceleration)
        with args.disk.open('rb') as disk, patch.open('rb') as app:
            media = AppPartitionOverlay(disk, app)
            if manifest.get('emulator_utc_offset') is not None:
                media.enable_host_utc(manifest['emulator_utc_offset'])
            card = ReadOnlyHsMmc(media, first_lba=DISK_START_LBA, writable_lbas=(
                DISK_START_LBA, DISK_START_LBA + args.disk.stat().st_size // 512))
            card.overlay.update(settings)
            output = args.output / 'virtual-phone'
            output.with_suffix('.serial.log').write_bytes(b'')
            runner = (NativePeerStopRun if args.peer_video_stop else NativeOutStallRun if args.stall_bulk_out else
                      NativeRecoveryRun if args.startup_fault else NativeFailureRun if args.drop_after_discovery else
                      NativeIntegrationRun if args.stream_frames else ReplugNativeAutoRun if args.native_auto and args.replug_after_frame else
                      ReplugNativeMenuRun if args.replug_after_frame else NativeAutoRun if args.native_auto else
                      NativeMenuVideoRun if args.native_menu else GuestVideoRun)
            rtc = None
            if args.guest_rtc:
                from gd13my_rtc import EpsonRtc

                rtc = EpsonRtc()
            run = runner(args.rom.read_bytes(), card, IgnoreViewerMessages(), SimpleQueue(), Event(), Event(),
                         output, phone_port=phone, auto_calibrate=args.calibrate or native_navigation is not None,
                         usb_clock_units=round(args.usb_clock_mhz * 1_000_000),
                         rtc=rtc, virtual_bluetooth=args.virtual_bluetooth, virtual_camera=args.rear_camera_source,
                         **({'cycles': args.cycles, 'camera': args.camera, 'restore_map': args.restore_map,
                             'reopen': args.reopen, 'soak_seconds': args.soak_seconds,
                             'min_free_bytes': args.min_free_gib * 2**30,
                             'detach_in_reverse': args.detach_in_reverse}
                            if args.stream_frames else {}),
                         **({'display_mode': 2, 'assist_navi_start': True, 'assist_touch_calibration': True}
                            if native_navigation else {}))
            if args.stream_frames:
                run.expect_manual_return = args.expect_manual_return
            run.capture_ddraw = bool(args.ce_ddraw_provider)
            if args.native_menu_touch is not None:
                run.native_menu_touch = tuple(args.native_menu_touch)
            if args.vid1_host_backend:
                run.attach_host_vid1(args.vid1_host_backend)
            if args.host_filetime:
                from gd13my_guest_clock import install_test_filetime
                utc_calls = install_test_filetime(run)
            if args.stall_bulk_out:
                run.auto_projection = bool(args.native_auto)
            with progress_path.open('a', encoding='utf-8') as log:
                print(json.dumps({'stage': 'emulator-starting', 'host_monotonic': monotonic()}), file=log)
            if image is not None:
                run.reference_rgb = packed_rgb(image)
            if args.stream_frames:
                phone.clock = run.clock_ticks
                if args.gearhead_startup and args.auto_preferences in ('usb', 'boot', 'both'):
                    run.auto_projection = True
            renderer = GuestGL(run, native_navigation) if native_navigation else None
            run.stock_renderer = renderer
            pcm = None
            started = monotonic()
            try:
                if args.capture_guest_pcm:
                    from gd13my_guest_audio import GuestAudioOutput, GuestAudioSettings, PcmCapture

                    audio_settings = GuestAudioSettings(volume=0.25, source=args.capture_guest_pcm, capture_only=True)
                    pcm = GuestAudioOutput(PcmCapture(output.with_suffix('.guest-pcm.wav')), audio_settings)
                    pcm.attach(run, GUEST_TICKS_PER_SECOND)
                    run.audio_output = pcm
                    run.micom.media_changed = pcm.set_stock_media
                    pcm.start()
                report = run.run_window(args.seconds)
            finally:
                if pcm is not None:
                    pcm.close()
                if run.guest_vid1 is not None:
                    run.guest_vid1.close()
                if renderer is not None:
                    renderer.close()
            status = {'stop': report['stop'], 'version': phone.version, 'mutual_tls': phone.tls.ready,
                      'foreground_confirmed': b'i30 virtual phone probe acquired foreground.' in run.uart.output,
                      'video_service': phone.discovery, 'audio_released': phone.audio_released,
                      'media_acks': phone.acks, 'lcd_pixels_rgb': run.pixels,
                      'boot_clock_mhz': args.boot_clock_mhz,
                      'usb_clock_mhz': args.usb_clock_mhz,
                      'settings_seeded_sectors': len(settings),
                      'transfers': phone.transfers, 'wall_seconds': round(monotonic() - started, 3)}
            if pcm is not None:
                status['guest_pcm'] = pcm.snapshot()
            ui_phone = getattr(run, 'phone_port', phone)
            if candidate:
                status['ce_candidate_sha256'] = {name: sha256(data).hexdigest() for name, data in candidate.items()}
            if args.ce_ddraw_provider:
                status['ddraw_overlay_sample'] = run.ddraw_sample
                status['ddraw_presented'] = b'i30 CE DirectDraw UYVY output presented.' in run.uart.output
            if args.client_identity:
                presented = phone.tls.tls.getpeercert(binary_form=True) if phone.tls.ready else None
                status['client_leaf_sha256'] = sha256(presented).hexdigest() if presented else None
                status['selected_client_verified'] = presented == expected_leaf
            if args.host_filetime:
                status['host_filetime_api_hit'] = bool(utc_calls)
            if run.guest_vid1 is not None:
                status['guest_vid1'] = run.guest_vid1.report()
            if run.rear_camera is not None:
                status['rear_camera_source'] = run.rear_camera.report()
            if run.bluetooth is not None:
                status['virtual_bluetooth'] = run.bluetooth.status()
            if rtc is not None:
                status['guest_rtc'] = {'reads': rtc.read_count, 'writes': rtc.write_count, 'offset': rtc.offset}
            if args.expect_night_sensor:
                status['night_mode'] = phone.night_mode
                if args.replug_after_frame:
                    status['replug_night_mode'] = ui_phone.night_mode
            if args.drop_after_discovery:
                status['failure_screen_captured'] = run.failure_screen
            if args.startup_fault:
                status['startup_fault'] = args.startup_fault
                status['startup_suspended'] = run.uart.output.count(
                    b'i30 Android Auto automatic startup suspended after repeated failures.')
                status['observed_after_tap'] = run.observed_after_tap
                status['usb_listener_started'] = b'i30 USB attach ready.' in run.uart.output
            if args.stall_bulk_out:
                status.update(out_irq_withheld=run.out_irq_withheld, stock_map_returned=run.map_returned,
                              cable_still_connected=phone.controller.connected)
            if args.peer_video_stop:
                status.update(video_stop_sent=run.stop_offset is not None, stock_map_returned=run.map_returned,
                              usb_callback_returned=run.usb_callback_returned,
                              cable_still_connected=phone.controller.connected)
            if args.ui_config_experiment:
                status.update(ui_config_requests=ui_phone.ui_config_requests,
                              ui_config_replies=ui_phone.ui_config_replies)
            if args.ui_config_discovery:
                status['discovery_ui_configs'] = ui_phone.discovery_ui_configs
            if image is not None:
                status['source_image'] = str(args.frame_image)
                status['lcd_rgb_mean_absolute_error'] = run.lcd_mean_error
            if args.interleave_control:
                status['interleaved_control_pongs'] = phone.pongs
            if args.audio_query:
                status['wave_format_query'] = {direction.decode(): int(result, 16) for direction, result in
                                               re.findall(rb'i30 WAVE query (OUT|IN): ([a-f0-9]{8})', run.uart.output)}
                status['wave_device_count'] = {direction.decode(): int(result, 16) for direction, result in
                                               re.findall(rb'i30 WAVE devices (OUT|IN): ([a-f0-9]{8})', run.uart.output)}
                status['wave_caps_return'] = {direction.decode(): int(result, 16) for direction, result in
                                               re.findall(rb'i30 WAVE caps (OUT|IN): ([a-f0-9]{8})', run.uart.output)}
                status['wave_caps_data'] = {direction.decode(): result.decode() for direction, result in
                                            re.findall(rb'i30 WAVE data (OUT|IN): ([a-f0-9]{192})', run.uart.output)}
            if args.native_menu or args.native_auto:
                status.update(stock_navigation=run.navigation_ready, stock_menu=NAVIGATION_MENU_ACK in run.uart.output,
                              stock_consent=b'BUTTON_PUSH_AGREE_ON' in run.uart.output,
                              projection_tap_sent=run.projection_tap_sent,
                              boot_auto=bool(args.native_auto),
                              stock_display_publisher=b'i30 OEM MICOM display publisher ready.' in run.uart.output,
                              native_z_order=b'i30 native projection placed immediately above the stock map.' in run.uart.output)
            if args.replug_after_frame:
                status.update(cable_detached=run.detach_offset is not None,
                              display_released=run.attach_offset is not None,
                              replug_tls=run.attach_offset is not None and run.phone_port.tls.ready,
                              replug_media_acks=run.phone_port.acks if run.attach_offset is not None else 0,
                              replug_pixels_rgb=run.replug_pixels)
            if args.stream_frames:
                status.update(cycles=run.completed, integration_stage=run.stage,
                              stock_map_activity=run.map_activity,
                              last_touches=run.phone_port.touches, last_focus=run.phone_port.focus_history,
                              nominal_fps=args.fps, camera_sent_tick=run.camera_sent_tick,
                              camera_focus_tick=run.camera_focus_tick, camera_resumed_tick=run.camera_resumed_tick,
                              camera_clear_tick=run.camera_clear_tick, camera_projection_tick=run.camera_projection_tick,
                              camera_touch_suppressed=run.camera_touch_suppressed, camera_error=run.camera_error,
                              reverse_reattach_version=run.reverse_reattach_version,
                              stock_ui_restored=run.map_returned,
                              manual_closed=run.manual_closed, manual_reopened=run.manual_reopened,
                              manual_reopen_av=run.manual_reopen_av,
                              disk_reserve_reached=run.disk_reserve_reached,
                              guest_instructions=report.get('instructions'))
            if args.capture_guest_pcm:
                expected = [400 + 100 * i + offset for i in range(args.cycles + int(args.reopen))
                            for offset in (0, 50)]
                status['pcm_tone_blocks'] = captured_tones(output.with_suffix('.guest-pcm.wav'), expected)
            if args.gearhead_startup:
                status['gearhead'] = dict(startup=args.gearhead_startup, av=args.gearhead_av,
                                          audio_route=args.audio_route, advertised_channels=phone.advertised_channels,
                                          steps=phone.steps, start=phone.video_started,
                                          playback_ack=phone.playback_ack,
                                          playback_restart_ack=phone.playback_restart_ack, mic_status=phone.mic_status,
                                          mic_closed=phone.mic_closed, mic_bytes=phone.mic_bytes,
                                          mic_blocks=phone.mic_blocks, mic_nonzero=phone.mic_nonzero,
                                          waveout_queued=b'event=first_pcm_playback_queued' in run.uart.output)
            if args.soak_seconds:
                status['soak_requested_seconds'] = args.soak_seconds
                status['soak_elapsed_seconds'] = (round((run.soak_finished or monotonic()) - run.soak_started, 3)
                                                  if run.soak_started is not None else 0)
                status['serial_truncated_bytes'] = run.uart.truncated_bytes
            if args.field_log and not run.disk_reserve_reached:
                field_log = read_field_log(disk, card, staging)
                (args.output / 'field-diagnostics.log').write_bytes(field_log)
                status['field_log_bytes'] = len(field_log)
                summary = summarize_field_log(field_log) if len(field_log) <= LOG_LIMIT else None
                status['field_log_complete'] = bool(summary and summary['complete_samples'] and
                                                    summary['events'].get('projection_cleanup'))
                if summary:
                    status['field_log_complete_samples'] = summary['complete_samples']
                    status['field_log_incomplete_samples'] = summary['incomplete_samples']
                    status['field_log_malformed_lines'] = summary['malformed_lines']
                neon_states = re.findall(rb' neon_bgra ([0-2]) 0\n', field_log)
                status['field_neon_states'] = sorted({int(state) for state in neon_states})
                modes = re.findall(rb' video_mode ([0-9]+) 0\n', field_log)
                status['field_video_modes'] = sorted({int(mode) for mode in modes})
            if args.stream_frames and run.startup_error:
                status['projection_startup_error'] = run.startup_error
    (args.output / 'virtual-phone.json').write_text(json.dumps(status, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(status, indent=2))
    if status.get('projection_startup_error') or status.get('disk_reserve_reached'):
        return False
    if args.vid1_host_backend and not status['guest_vid1']['calls'].get('decoded'):
        return False
    if args.capture_guest_pcm and (min(status['pcm_tone_blocks'].values()) < 2 or
                                   not status['guest_pcm'].get('media_blocks') or
                                   status['guest_pcm'].get('output_errors')):
        return False
    if args.client_identity and not args.startup_fault and not status['selected_client_verified']:
        return False
    if args.field_log and not status['field_log_complete']:
        return False
    if args.neon_bgra and status['field_neon_states'] not in ([1], [2]):
        return False
    if args.acceleration and status['field_video_modes'] != list(ACCELERATION_MARKERS[args.acceleration]):
        return False
    if args.startup_fault:
        return (status['stock_navigation'] and status['stock_menu'] and status['observed_after_tap'] and
                not status['usb_listener_started'] and not status['native_z_order'] and
                status['startup_suspended'] == (1 if args.startup_fault == 'missing-usb' else 0))
    if args.drop_after_discovery:
        return bool(status['mutual_tls'] and status['video_service'] and status['failure_screen_captured'] and
                    not status['media_acks'])
    if args.stall_bulk_out:
        return bool(status['media_acks'] and status['out_irq_withheld'] and status['stock_map_returned']
                    and status['cable_still_connected'])
    if args.peer_video_stop:
        return all(status[name] for name in ('media_acks', 'video_stop_sent', 'stock_map_returned',
                                             'usb_callback_returned', 'cable_still_connected'))
    if args.gearhead_startup:
        if not phone.video_started or (args.gearhead_av in ('playback', 'both') and not phone.playback_restart_ack):
            return False
        if not microphone_passed(phone):
            return False
        if args.audio_route in ('stock-bt', 'stock-bt-compat') and status['gearhead']['waveout_queued']:
            return False
    if args.expect_night_sensor and (status['night_mode'] is None or
                                    (args.replug_after_frame and status['replug_night_mode'] is None)):
        return False
    if args.interleave_control and status['interleaved_control_pongs'] != 1:
        return False
    if args.audio_query and any(set(status[key]) != {'OUT', 'IN'} for key in
                                ('wave_format_query', 'wave_device_count', 'wave_caps_return')):
        return False
    if args.ui_config_experiment and not (status['ui_config_requests'] and status['ui_config_replies']):
        return False
    if args.ui_config_discovery and not status['discovery_ui_configs']:
        return False
    if args.stream_frames:
        return (len(status['cycles']) == args.cycles and
                all(c.get('display_released') and c['after_rgb'] and c['touch_cases_passed'] for c in status['cycles']) and
                (not args.soak_seconds or
                 (status['soak_elapsed_seconds'] >= args.soak_seconds and not status['serial_truncated_bytes'] and
                  all(c['mutual_tls'] and c['frames_sent'] == c['frames_acked'] and c['gearhead_av_passed'] and
                      (not args.camera or c['camera_resumed'] or c['detached_in_reverse'])
                      for c in status['cycles']))) and
                (not args.detach_in_reverse or (status['cycles'][0]['detached_in_reverse'] and
                                                status['reverse_reattach_version'])) and
                (not args.restore_map or status['stock_ui_restored']) and
                (not args.expect_manual_return or
                 (status['integration_stage'] == 'map-reopened' and
                  all(c.get('manual_session_destroyed') for c in status['cycles']))) and
                (not args.reopen or (status['manual_closed'] and status['manual_reopened'])) and
                (not (args.reopen and args.capture_guest_pcm) or status['manual_reopen_av']) and
                (not args.camera or (status['camera_projection_tick'] is not None and status['camera_touch_suppressed'])))
    if image is not None:
        return bool(status['mutual_tls'] and status['media_acks'] and run.lcd_mean_error is not None and
                    run.lcd_mean_error <= LCD_RGB_ERROR_LIMIT)
    video_rendered = bool(status['media_acks'] and status['lcd_pixels_rgb'] and all(
        red > 210 and green < 35 and blue < 35 for red, green, blue in status['lcd_pixels_rgb']))
    if native_navigation and args.replug_after_frame:
        # The native projection window is not the active scanout, so its layer
        # cannot be sampled here. The guest frame marker plus phone ACKs is the
        # deterministic evidence for this path.
        video_rendered = bool(status['media_acks'] and FIRST_FRAME in run.uart.output)
    native_verified = True
    if args.native_menu:
        native_verified = all(status[key] for key in
                              ('stock_consent', 'stock_navigation', 'stock_menu', 'projection_tap_sent',
                               'stock_display_publisher', 'native_z_order'))
    elif args.native_auto:
        native_verified = all(status[key] for key in
                              ('stock_consent', 'stock_navigation', 'boot_auto',
                               'stock_display_publisher', 'native_z_order'))
    # A replug is not proven by display pixels alone: require the new mutual
    # TLS session and at least one media ACK after the cable came back.
    return (video_rendered and
            (not args.replug_after_frame or (status['replug_pixels_rgb'] is not None and
                                             status['replug_tls'] and status['replug_media_acks'])) and
            native_verified)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--ce-build', type=Path, help='Overlay a ROM-audited build on the disposable test copy')
    parser.add_argument('--client-identity', type=Path,
                        help='Directory with i30-aare-client.pem and i30-aare-client-key.pem for the disposable guest')
    parser.add_argument('--ce-ddraw-provider', type=Path, help='Add the audited SDK provider to the disposable image')
    parser.add_argument('--disk', type=Path, required=True)
    parser.add_argument('--rom', type=Path, default=kernel.ROM_PATH)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--openssl', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frame-image', type=Path, help='Project an 800×480 local image during an isolated LCD test')
    parser.add_argument('--interleave-control', action='store_true',
                        help='Send a control ping between fragments of a video frame during an isolated LCD test')
    parser.add_argument('--audio-query', action='store_true', help='Probe PCM formats in the isolated WinCE LCD bench')
    parser.add_argument('--ui-config-experiment', action='store_true',
                        help='Expect an HU 0x8009 UiConfig request and answer with 0x800A')
    parser.add_argument('--ui-config-discovery', action='store_true',
                        help='Require VideoConfiguration.ui_config in service discovery')
    parser.add_argument('--seconds', type=int, default=230)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--lcd-bench', action='store_true', help='Use the display in the isolated LCD test')
    mode.add_argument('--owned-window', action='store_true', help='Exercise the native window handoff using the current foreground owner')
    mode.add_argument('--native-menu', type=Path, metavar='STOCK_GDDNAVI',
                      help='Use the patched stock menu with the original navigation PE as the GLES reference')
    mode.add_argument('--native-auto', type=Path, metavar='STOCK_GDDNAVI',
                      help='Verify the guest boot-auto receiver without tapping the Android Auto menu')
    parser.add_argument('--native-menu-touch', nargs=2, type=int, metavar=('X', 'Y'),
                        help='Use a different launcher position on the 800x480 native menu')
    parser.add_argument('--calibrate', action='store_true', help='Complete the stock touch calibration before creating the test window')
    parser.add_argument('--expect-night-sensor', action='store_true',
                        help='Require the night-mode sensor subscription and initial event')
    parser.add_argument('--stock-ui', action='store_true',
                        help='Use the generic Android Auto screens with the virtual phone identity')
    parser.add_argument('--auto-preferences', choices=('off', 'usb', 'boot', 'both'),
                        help='Set the startup preference files in the disposable test image')
    parser.add_argument('--drop-after-discovery', action='store_true',
                        help='Withhold channel opens and capture the native manual retry screen')
    parser.add_argument('--startup-fault', choices=('missing-usb', 'safe-mode'),
                        help='Verify OEM boot and menu access with the USB module missing or projection disabled')
    parser.add_argument('--replug-after-frame', action='store_true',
                        help='Disconnect after the first native frame and verify a fresh projected session')
    parser.add_argument('--stall-bulk-out', action='store_true',
                        help='Withhold bulk OUT completion and verify the native map returns with USB connected')
    parser.add_argument('--peer-video-stop', action='store_true',
                        help='Verify stock map and USB cleanup when the phone sends only video STOP')
    parser.add_argument('--stream-frames', type=int, default=0,
                        help='Drive native touches during this many 800x480 H.264 frames')
    parser.add_argument('--gearhead-startup', choices=('request', 'await'),
                        help='Replay the stock handset handshake, then send or wait for video focus')
    parser.add_argument('--gearhead-av', choices=('inactive', 'playback', 'microphone', 'both', 'mic-pcm'), default='inactive',
                        help='Exercise WaveOut or WaveIn after the replayed startup')
    parser.add_argument('--capture-guest-pcm', choices=('wave', 'dma'),
                        help='Require nonzero virtual-phone PCM in a bounded host WAV and skip microphone exercise')
    parser.add_argument('--audio-route', choices=('stock-bt', 'stock-bt-compat', 'aa-usb'),
                        help='Set the DiskA3 preference and require the corresponding Gearhead discovery channels')
    parser.add_argument('--fps', type=int, choices=(15, 24, 30), default=15)
    parser.add_argument('--cycles', type=int, default=1, help='Repeat native USB attach, input and display release')
    parser.add_argument('--soak-seconds', type=int, default=0,
                        help='Schedule streaming and reconnects in one WinCE boot for this much host time')
    parser.add_argument('--min-free-gib', type=int, default=0,
                        help='Stop native streaming cleanly if the output drive drops below this reserve')
    parser.add_argument('--field-log', action='store_true',
                        help='Enable and extract the native diagnostics from a disposable DiskA3')
    parser.add_argument('--neon-bgra', action='store_true',
                        help='Select the gated GDI NEON converter in the disposable DiskA3')
    parser.add_argument('--acceleration', choices=ACCELERATION_MARKERS,
                        help='Test a runtime video selection through the disposable DiskA3')
    parser.add_argument('--vid1-host-backend', choices=('software', 'd3d11va', 'dxva2'),
                        help='Require output from the emulator VID1 H.264 driver endpoint')
    parser.add_argument('--camera', action='store_true', help='Inject the OEM reverse-gear event during the first stream')
    parser.add_argument('--rear-camera-source', action='store_true',
                        help='Require CCDC capture during reverse focus using the virtual countdown source')
    parser.add_argument('--detach-in-reverse', action='store_true',
                        help='Keep reverse engaged through first USB detach and the next version exchange')
    parser.add_argument('--restore-map', action='store_true', help='Tap the stock map button after the last USB detach')
    parser.add_argument('--reopen', action='store_true', help='Check a fresh TLS session after manually reopening AA')
    parser.add_argument('--expect-manual-return', action='store_true',
                        help='Require listener shutdown and window teardown on detach, then relaunch via stock menu')
    parser.add_argument('--usb-clock-mhz', type=float, default=64)
    parser.add_argument('--host-filetime', action='store_true',
                        help='Provide host UTC through the emulated FILETIME API without modifying APP members')
    parser.add_argument('--guest-rtc', action='store_true', help='Attach the Epson I2C calendar')
    parser.add_argument('--virtual-bluetooth', action='store_true', help='Attach the virtual COM4 startup link')
    parser.add_argument('--boot-clock-mhz', type=float, default=4.5)
    args = parser.parse_args()
    if args.native_menu_touch is not None:
        x, y = args.native_menu_touch
        if not args.native_menu or not (0 <= x < 800 and 0 <= y < 480):
            parser.error('--native-menu-touch requires --native-menu and coordinates inside 800x480')
    if args.vid1_host_backend and (args.acceleration != 'dsp' or not args.stream_frames):
        parser.error('--vid1-host-backend requires DSP acceleration and a sustained native-video session')
    if args.rear_camera_source and not (args.camera and args.stream_frames):
        parser.error('--rear-camera-source requires reverse focus during a native-video session')
    if args.detach_in_reverse and not (args.rear_camera_source and args.soak_seconds and args.cycles >= 2):
        parser.error('--detach-in-reverse requires the rear camera source and at least two timed sessions')
    if args.ce_ddraw_provider and (not args.ce_build or not (args.native_menu or args.native_auto)):
        parser.error('--ce-ddraw-provider requires an audited CE build and native projection window')
    if args.peer_video_stop and (not args.native_menu or args.stream_frames or args.startup_fault or
                                 args.drop_after_discovery or args.replug_after_frame or args.stall_bulk_out):
        parser.error('--peer-video-stop requires standalone --native-menu')
    if args.stall_bulk_out and (not (args.native_menu or args.native_auto) or args.stream_frames or args.startup_fault or
                                args.drop_after_discovery or args.replug_after_frame):
        parser.error('--stall-bulk-out requires standalone --native-menu or --native-auto')
    if args.frame_image and not args.lcd_bench:
        parser.error('--frame-image requires --lcd-bench')
    if args.interleave_control and not args.lcd_bench:
        parser.error('--interleave-control requires --lcd-bench')
    if args.audio_query and not args.lcd_bench:
        parser.error('--audio-query requires --lcd-bench')
    native_navigation = args.native_menu or args.native_auto
    if args.drop_after_discovery and (not args.native_menu or args.stream_frames or args.replug_after_frame):
        parser.error('--drop-after-discovery requires a standalone --native-menu test')
    if args.startup_fault and (not args.native_menu or not args.stock_ui or args.auto_preferences != 'both' or
                               args.stream_frames or args.replug_after_frame or args.drop_after_discovery):
        parser.error('--startup-fault requires standalone --native-menu, --stock-ui and --auto-preferences both')
    if args.replug_after_frame and not native_navigation:
        parser.error('--replug-after-frame requires --native-menu or --native-auto')
    if args.stream_frames and (not args.native_menu or args.native_auto or args.replug_after_frame or args.stream_frames < 12):
        parser.error('--stream-frames requires --native-menu and at least 12 frames')
    if args.gearhead_startup and (not args.stock_ui or not args.stream_frames or
                                 (args.cycles != 1 and not args.soak_seconds)):
        parser.error('--gearhead-startup requires --stock-ui, --stream-frames and a single cycle')
    if args.soak_seconds and (not args.gearhead_startup or args.soak_seconds < 1 or
                              args.seconds < args.soak_seconds + 120):
        parser.error('--soak-seconds requires Gearhead streaming and 120 seconds of boot margin')
    if args.min_free_gib < 0 or (args.min_free_gib and not args.stream_frames):
        parser.error('--min-free-gib requires a positive reserve and the native streaming test')
    if args.field_log and (not args.ce_build or not args.stream_frames):
        parser.error('--field-log requires an audited CE build and the native streaming test')
    if args.neon_bgra and not args.field_log:
        parser.error('--neon-bgra requires --field-log to verify the selected route')
    if args.acceleration and not args.field_log:
        parser.error('--acceleration requires --field-log to verify the runtime selection')
    if args.gearhead_av != 'inactive' and not args.gearhead_startup:
        parser.error('--gearhead-av requires --gearhead-startup')
    if args.capture_guest_pcm and (args.gearhead_av != 'playback' or not args.gearhead_startup):
        parser.error('--capture-guest-pcm requires --gearhead-av playback and Gearhead startup')
    if args.audio_route and not args.gearhead_startup:
        parser.error('--audio-route requires --gearhead-startup')
    if args.audio_route == 'stock-bt' and args.gearhead_av != 'inactive':
        parser.error('Stock Bluetooth discovery does not open USB audio or microphone channels')
    if args.cycles < 1 or (not args.stream_frames and (args.camera or args.restore_map or args.cycles != 1)):
        parser.error('--cycles, --camera and --restore-map require the native streaming test')
    if args.reopen and (not args.restore_map or not args.stock_ui or args.auto_preferences != 'off'):
        parser.error('--reopen requires --restore-map, --stock-ui and --auto-preferences off')
    if args.expect_manual_return and (not args.reopen or args.detach_in_reverse):
        parser.error('--expect-manual-return requires --reopen without --detach-in-reverse')
    if not 4.5 <= args.usb_clock_mhz <= 100:
        parser.error('--usb-clock-mhz must be between 4.5 and 100')
    if not 1 <= args.boot_clock_mhz <= 64:
        parser.error('--boot-clock-mhz must be between 1 and 64')
    if args.calibrate and (args.owned_window or args.lcd_bench):
        parser.error('--calibrate applies to the test window only')
    sys.exit(0 if verify(args) else 1)


if __name__ == '__main__':
    main()
