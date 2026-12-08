from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import wave

from gd13my_guest_audio import (GuestAudioOutput, GuestAudioSettings, PcmCapture, QUEUE_BYTES,
                                WODM_CLOSE, WODM_PAUSE, WODM_RESTART, pcm_format)
from i30_receiver.audio import MUSIC, Pcm, pcm_bytes, samples


def format_bytes(rate, channels, bits):
    align = channels * bits // 8
    return struct.pack('<HHIIHH', 1, channels, rate, rate * align, align, bits)


class GuestAudioTests(unittest.TestCase):
    def setUp(self):
        self.settings = GuestAudioSettings(volume=1.0)
        self.sink = GuestAudioOutput(None, self.settings)

    def test_wave_formats_validate_block_alignment_and_convert_44100(self):
        fmt, bits = pcm_format(format_bytes(44100, 2, 16))
        self.assertEqual((fmt, bits), (Pcm(44100, 2), 16))
        self.assertIsNone(pcm_format(format_bytes(48000, 6, 16)))
        self.assertIsNone(pcm_format(format_bytes(0, 2, 16)))
        self.sink.open_stream(1, 0, fmt, bits)
        self.sink.push(1, pcm_bytes([2000, -3000] * 882))
        self.assertEqual(samples(self.sink.take_block()).tolist(), [2000, -3000] * 960)

    def test_guest_streams_mix_and_host_mute_drains_audio(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.open_stream(2, 1, Pcm(16000, 1), 8)
        self.sink.push(1, pcm_bytes([1000, -1000] * 960))
        self.sink.push(2, bytes([132]) * 320)
        self.assertEqual(samples(self.sink.take_block()).tolist(), [1274, 774] * 960)
        self.assertEqual(self.sink.snapshot()['guidance_and_media_blocks'], 1)
        self.settings.muted = True
        self.sink.push(1, pcm_bytes([1000, -1000] * 960))
        self.assertEqual(self.sink.take_block(), bytes(MUSIC.block_bytes()))
        self.assertEqual(self.sink.snapshot()['media_blocks'], 1)
        self.assertIsNone(self.sink.take_block())

    def test_silent_guidance_does_not_duck_media(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.open_stream(2, 1, MUSIC, 16)
        self.sink.push(1, pcm_bytes([1000, -1000] * 960))
        self.sink.push(2, bytes(MUSIC.block_bytes()))
        self.assertEqual(samples(self.sink.take_block()).tolist(), [1000, -1000] * 960)

    def test_virtual_radio_is_ducked_by_guidance_and_yields_to_guest_media(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.open_stream(2, 1, MUSIC, 16)
        self.sink.change_virtual_radio(True)
        radio = pcm_bytes([800, 800] * 960)
        self.sink.push_virtual_radio(radio)
        self.sink.push(2, pcm_bytes([2000, 2000] * 960))
        self.assertEqual(samples(self.sink.take_block()).tolist(), [2200, 2200] * 960)
        self.sink.push_virtual_radio(radio)
        media = pcm_bytes([600, -900] * 960)
        self.sink.push(1, media)
        self.assertEqual(self.sink.take_block(), media)
        self.sink.push_virtual_radio(radio)
        self.sink.change_virtual_radio(False)
        self.assertIsNone(self.sink.take_block())
        report = self.sink.snapshot()
        self.assertEqual((report['virtual_radio_blocks'], report['media_blocks']), (1, 1))
        self.assertEqual(report['guest_bytes'], len(radio) * 2)

    def test_pause_retains_pcm_and_close_drains_bounded_queue(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.control(0, 1, WODM_PAUSE, 0)
        self.sink.push(1, pcm_bytes([10, -10]) * (MUSIC.rate * 3))
        self.assertEqual(len(self.sink.streams[1].queue), QUEUE_BYTES)
        self.assertEqual(self.sink.stats['dropped_source_frames'], MUSIC.rate)
        self.assertIsNone(self.sink.take_block())
        self.sink.control(0, 1, WODM_RESTART, 0)
        self.assertEqual(samples(self.sink.take_block())[:2].tolist(), [10, -10])
        self.sink.control(0, 1, WODM_CLOSE, 0)
        while self.sink.take_block() is not None:
            pass
        self.assertFalse(self.sink.streams)

    def test_pcm_capture_writes_a_bounded_wave_without_winmm(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'capture.wav'
            sink = PcmCapture(path)
            sink.remaining = 4
            data = pcm_bytes([250, -125, -50, 100])
            sink.start()
            sink.write(data)
            sink.write(data)
            sink.close()
            with wave.open(str(path), 'rb') as pcm:
                self.assertEqual((pcm.getnchannels(), pcm.getframerate(), pcm.getnframes()), (2, 48000, 1))
                self.assertEqual(pcm.readframes(1), data[:4])
