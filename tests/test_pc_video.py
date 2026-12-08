from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_pc_video import inspect_clip
from gd13my_guest_vid1 import CLEANUP, DECODE, GuestRam, GuestVid1
from gd13my_vid1 import HostVid1Decoder, Vid1Layout
from i30_receiver.mock import synthetic_h264
from i30_receiver.video import H264Decoder

try:
    import av
except ImportError:
    av = None


class GuestVid1OwnershipTests(unittest.TestCase):
    def test_native_decode_and_cleanup_do_not_read_unowned_guest_arguments(self):
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1

        handle = 0x10000
        endpoint = GuestVid1.__new__(GuestVid1)
        endpoint.physical = 0x8000
        endpoint.slots = {(handle + 4, 1): object()}
        endpoint.physical_matches = Mock(return_value=True)
        cpu = Mock()
        for cmd in (CLEANUP, DECODE):
            registers = {UC_ARM_REG_R0: handle, UC_ARM_REG_R1: cmd}
            cpu.reg_read.side_effect = registers.__getitem__
            with patch('gd13my_guest_vid1.GuestRam') as memory:
                endpoint.ioctl(cpu, 0x8000, 4, None)
            memory.assert_not_called()
        cpu.reg_write.assert_not_called()


@unittest.skipUnless(av is not None, "optional PyAV dependency is absent")
class PcVideoTests(unittest.TestCase):
    def test_vid1_plane_write_preserves_padding_across_nonadjacent_guest_pages(self):
        from unicorn import UC_ARCH_ARM, UC_MODE_ARM, Uc

        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(0x10000, 0x4000)
        cpu.mem_write(0x10000, b'\xa5' * 0x4000)
        run = SimpleNamespace(cpu=cpu, contains_ram=lambda physical, size: 0x10000 <= physical <= 0x14000 - size)
        layout = Vid1Layout(64, 3, 192)
        pages = {0x80000000: 0x11000, 0x80001000: 0x13000}
        with patch('gd13my_guest_vid1.translate',
                   side_effect=lambda _cpu, va: SimpleNamespace(physical=pages[va], l1=0xc02, l2=None)):
            surface = GuestRam(run, 0x80000fc0, layout.span_bytes, writable=True)
        frame = av.VideoFrame(64, 3, 'uyvy422')
        plane, = frame.planes
        data = b''.join(bytes([40 + row]) * plane.line_size for row in range(3))
        plane.update(data)
        surface.write_plane(plane, layout)
        expected = (b'\x28' * 128 + b'\xa5' * 64 + b'\x29' * 128 +
                    b'\xa5' * 64 + b'\x2a' * 128)
        self.assertEqual(surface.read(), expected)
        self.assertEqual(cpu.mem_read(0x12000, 4096), b'\xa5' * 4096)

    def test_vid1_output_respects_surface_pitch_and_releases_decoder_slot(self):
        layout = Vid1Layout(800, 480, 1632)
        guard = b'\xa5' * 32
        surface = bytearray(b'\xa5' * (layout.height * layout.pitch))
        decoder = HostVid1Decoder(av, 'software', layout)
        def write(offset, pixels):
            surface[offset:offset + len(pixels)] = pixels
        units = synthetic_h264(av)
        for unit in units:
            self.assertEqual(decoder.decode(unit, write), len(unit))
        self.assertEqual(decoder.frames, 3)
        self.assertNotEqual(surface[:layout.row_bytes], b'\xa5' * layout.row_bytes)
        for row in range(layout.height):
            end = (row + 1) * layout.pitch
            self.assertEqual(surface[end - len(guard):end], guard)
        decoder.close()
        with self.assertRaisesRegex(ValueError, 'released'):
            decoder.decode(units[0], write)

    def test_unavailable_dxva_keeps_annex_b_video_decoding(self):
        with patch('av.codec.hwaccel.HWAccel', side_effect=OSError('test device missing')):
            decoder = H264Decoder(av, 'dxva2')
        source = synthetic_h264(av)
        frames = [frame for chunk in source for frame in decoder.push(chunk)]
        frames.extend(decoder.finish())
        self.assertTrue(decoder.fallback)
        self.assertFalse(decoder.codec.is_hwaccel)
        self.assertEqual([(frame.width, frame.height) for frame in frames], [(800, 480)] * 3)

    def test_packaged_session_decodes_video_and_sends_encrypted_tap(self):
        build = Path(__file__).resolve().parents[1] / "build/i30-receiver.pyz"
        if not build.is_file():
            self.skipTest("Build the zipapp first to test its entry point")
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory) / "session.png"
            run = subprocess.run([sys.executable, str(build), "mock", "--tap", "44", "440",
                                  "--video-preview", str(preview)], capture_output=True, text=True, timeout=25)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            summary = json.loads(run.stdout.splitlines()[-1])
            self.assertEqual((summary["decoded_video_frames"], summary["mock_touch_reports"]), (3, 2))
            self.assertTrue(summary["graceful_shutdown"])
            with av.open(str(preview)) as png:
                frame = next(png.decode(video=0))
                self.assertEqual((frame.width, frame.height), (800, 480))

    def test_decodes_and_flushes_annex_b_without_overwriting_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "test.h264"
            preview = Path(directory) / "first.png"
            encoder = av.CodecContext.create("libx264", "w")
            encoder.width, encoder.height = 64, 48
            encoder.pix_fmt = "yuv420p"
            encoder.time_base = Fraction(1, 30)
            with clip.open("wb") as stream:
                for index in range(6):
                    frame = av.VideoFrame(64, 48, "yuv420p")
                    frame.pts = index
                    for plane, value in zip(frame.planes, (32 + index * 20, 128, 128)):
                        plane.update(bytes([value]) * plane.buffer_size)
                    for packet in encoder.encode(frame):
                        stream.write(bytes(packet))
                for packet in encoder.encode():
                    stream.write(bytes(packet))

            result = inspect_clip(av, clip, preview)
            self.assertEqual((result["frames"], result["resolutions"]), (6, ["64x48"]))
            self.assertEqual(preview.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            with self.assertRaises(FileExistsError):
                inspect_clip(av, clip, preview)

    def test_empty_stream_has_no_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "empty.h264"
            clip.touch()
            preview = Path(directory) / "unused.png"
            with self.assertRaisesRegex(ValueError, "no decodable frames"):
                inspect_clip(av, clip, preview)
            self.assertFalse(preview.exists())
