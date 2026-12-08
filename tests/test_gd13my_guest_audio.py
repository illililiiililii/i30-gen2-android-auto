from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from gd13my_guest_audio import (GuestAudioOutput, GuestAudioSettings, PcmCapture, QUEUE_BYTES,
                                WODM_CLOSE, WODM_PAUSE, WODM_RESTART, WODM_SETVOLUME, pcm_format)
from gd13my_mmio import OmapSdMa
from i30_receiver.audio import MUSIC, Pcm, pcm_bytes, samples


def format_bytes(rate, channels, bits):
    align = channels * bits // 8
    return struct.pack('<HHIIHH', 1, channels, rate, rate * align, align, bits)


class GuestAudioTests(unittest.TestCase):
    def setUp(self):
        self.settings = GuestAudioSettings(volume=1.0)
        self.sink = GuestAudioOutput(None, self.settings)
        self.sink.set_stock_media(False, 35)

    def test_wave_formats_validate_block_alignment_and_convert_44100(self):
        fmt, bits = pcm_format(format_bytes(44100, 2, 16))
        self.assertEqual((fmt, bits), (Pcm(44100, 2), 16))
        self.assertIsNone(pcm_format(format_bytes(48000, 6, 16)))
        self.assertIsNone(pcm_format(format_bytes(0, 2, 16)))
        self.sink.open_stream(1, 0, fmt, bits)
        self.sink.push(1, pcm_bytes([2000, -3000] * 882))
        self.assertEqual(samples(self.sink.take_block()).tolist(), [2000, -3000] * 960)

    def test_wave_tap_keeps_guest_dma_running_without_duplicate_pcm(self):
        dma = SimpleNamespace(playback_clock=None, playback_sink=None)
        run = SimpleNamespace(dma=dma)
        with patch('gd13my_guest_audio.GuestWaveTap') as tap:
            self.sink.attach(run, 32768)
        tap.assert_called_once_with(run, self.sink)
        self.assertEqual(dma.playback_clock, (32768, 44100))
        self.assertIsNone(dma.playback_sink)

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
        self.sink.set_stock_media(False, 35)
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

    def test_inaudible_guest_stream_does_not_duck_or_suppress_radio(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.open_stream(2, 1, MUSIC, 16)
        self.sink.control(0, 1, WODM_SETVOLUME, 0)
        self.sink.control(1, 2, WODM_SETVOLUME, 0)
        self.sink.change_virtual_radio(True)
        self.sink.set_stock_media(False, 35)
        radio = pcm_bytes([800, -800] * 960)
        self.sink.push_virtual_radio(radio)
        self.sink.push(1, radio)
        self.sink.push(2, radio)
        self.assertEqual(self.sink.take_block(), radio)

    def test_stock_media_mute_keeps_guidance_and_obeys_independent_host_mute(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.open_stream(2, 1, MUSIC, 16)
        self.sink.set_stock_media(True, 15)
        media = pcm_bytes([1000, 1000] * 960)
        guide = pcm_bytes([500, 500] * 960)
        self.sink.push(1, media)
        self.sink.push(2, guide)
        self.assertEqual(self.sink.take_block(), guide)
        self.settings.muted = True
        self.sink.set_stock_media(False, 15)
        self.sink.push(1, media)
        self.sink.push(2, guide)
        self.assertEqual(self.sink.take_block(), bytes(len(media)))
        self.assertEqual(self.sink.snapshot()['stock_media_muted'], False)

    def test_stock_media_level_controls_guest_pcm_independently_of_host(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        pcm = pcm_bytes([350, -350] * 960)
        self.settings.volume = 0.5
        self.sink.set_stock_media(False, 15)
        self.sink.push(1, pcm)
        self.assertEqual(samples(self.sink.take_block())[:2].tolist(), [75, -75])
        self.assertEqual(self.settings.volume, 0.5)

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

    def test_dma_abort_discards_only_the_cancelled_port_before_restart(self):
        dma = OmapSdMa(None, 0, (None, None, None))
        self.settings.source = 'dma'
        self.sink.attach(SimpleNamespace(dma=dma), 32768)
        channel = dma.CHANNEL
        dma.playback[channel] = (10, 20, 0, 882, dma.MCBSP_TX)
        media = pcm_bytes([1000, 1000] * 882)
        guide = pcm_bytes([400, 400] * 882)
        self.sink.push_mcbsp(dma.MCBSP_TX, media)
        self.sink.push_mcbsp(dma.MCBSP_GUIDANCE, guide)
        dma.write(channel, 4, 0)
        self.assertEqual(samples(self.sink.take_block())[:8].tolist(), [400] * 8)
        self.sink.push_mcbsp(dma.MCBSP_TX, media)
        self.assertEqual(samples(self.sink.take_block())[:8].tolist(), [1000] * 8)

    def test_virtual_micom_effect_keeps_media_gain_and_coalesces_repeats(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        media = pcm_bytes([1000, -1000] * 960)
        self.sink.push(1, media)
        self.sink.play_micom_effect(2)
        self.sink.play_micom_effect(3)
        mixed = samples(self.sink.take_block())
        self.assertTrue(any(value != 1000 for value in mixed[::2]))
        self.assertTrue(all(left - right == 2000 for left, right in zip(mixed[::2], mixed[1::2])))
        self.sink.take_block()
        self.assertIsNone(self.sink.take_block())
        self.assertEqual(self.sink.snapshot()['virtual_beep_coalesced'], 1)

    def test_failed_micom_effect_allocation_leaves_media_playable(self):
        self.sink.open_stream(1, 0, MUSIC, 16)
        media = pcm_bytes([200, -200] * 960)
        self.sink.push(1, media)
        with patch('gd13my_guest_audio.virtual_micom_effect', side_effect=MemoryError):
            self.sink.play_micom_effect(2)
        self.assertEqual(self.sink.take_block(), media)
        self.assertEqual(self.sink.snapshot()['virtual_beep_dropped'], 1)

    def test_mixer_thread_releases_output_after_memory_failure(self):
        released = Event()
        self.sink.output = Mock()
        self.sink.output.write.side_effect = MemoryError('test PCM output')
        self.sink.output.close.side_effect = released.set
        self.sink.open_stream(1, 0, MUSIC, 16)
        self.sink.push(1, bytes(MUSIC.block_bytes()))
        self.sink.start()
        self.assertTrue(released.wait(2))
        self.sink.close()
        self.assertFalse(self.sink.thread.is_alive())
        self.assertEqual(self.sink.snapshot()['output_errors'], 1)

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
