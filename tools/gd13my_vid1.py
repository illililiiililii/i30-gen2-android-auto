"""Host H.264 decoding for the emulator's synchronous VID1 frame boundary."""

import re
from dataclasses import dataclass
from time import perf_counter

from i30_receiver.video import H264Decoder


MAX_ACCESS_UNIT = 1024 * 1024
NAL = re.compile(rb'\x00\x00\x01([\x01-\x7f])(.)', re.DOTALL)


@dataclass(frozen=True)
class Vid1Layout:
    width: int
    height: int
    pitch: int

    def __post_init__(self):
        if (not 0 < self.width <= 800 or self.width % 2 or not 0 < self.height <= 480
                or not 2 * self.width <= self.pitch <= 4096 or self.pitch % 2):
            raise ValueError('Unsupported VID1 UYVY surface')

    @property
    def row_bytes(self):
        return 2 * self.width

    @property
    def span_bytes(self):
        return self.pitch * (self.height - 1) + self.row_bytes


class HostVid1Decoder:
    """One guest decoder slot. All pixel writes finish before decode returns."""

    def __init__(self, av, backend, layout):
        from av.video.reformatter import VideoReformatter

        self.decoder = H264Decoder(av, backend)
        self.reformatter = VideoReformatter()
        self.av = av
        self.layout = layout
        self.frames = 0
        self.pixel_bytes = 0
        self.decode_seconds = 0.0
        self.copy_seconds = 0.0
        self.hardware_frames = 0
        self.closed = False

    def decode(self, access_unit, write, *, write_plane=None):
        if self.closed:
            raise ValueError('The VID1 decoder has been released')
        prefix = access_unit.find(b'\0\0\1', 0, 64)
        if not 0 < len(access_unit) <= MAX_ACCESS_UNIT or prefix < 0 or any(access_unit[:prefix]):
            raise ValueError('Invalid VID1 Annex B input')
        # Only a complete, single access unit is admitted. first_mb_in_slice=0
        # starts with the one-bit Exp-Golomb code. Fail closed on data partitioning.
        slices = [(header[0] & 31, payload[0]) for header, payload in NAL.findall(access_unit)
                  if 1 <= header[0] & 31 <= 5]
        if (not slices or slices[0][1] & 0x80 == 0 or sum(bool(prefix & 0x80) for _, prefix in slices) != 1
                or any(kind not in (1, 5) for kind, _ in slices)):
            raise ValueError('VID1 needs exactly one supported H.264 picture')

        start = perf_counter()
        packet = self.av.Packet(access_unit)
        packet.is_keyframe = slices[0][0] == 5
        frames = list(self.decoder.check_frames(self.decoder.decode_packet(packet)))
        self.decode_seconds += perf_counter() - start
        if len(frames) != 1:
            raise ValueError('VID1 did not complete one output picture')
        frame, = frames
        layout = self.layout
        if (frame.width, frame.height) != (layout.width, layout.height):
            raise ValueError('VID1 picture does not match the locked surface')

        start = perf_counter()
        packed = self.reformatter.reformat(frame, format='uyvy422').planes[0]
        if write_plane is not None:
            write_plane(packed, layout)
        else:
            pixels = memoryview(packed)
            if packed.line_size == layout.row_bytes == layout.pitch:
                write(0, pixels[:layout.span_bytes])
            else:
                for row in range(layout.height):
                    source = row * packed.line_size
                    write(row * layout.pitch, pixels[source:source + layout.row_bytes])
        self.copy_seconds += perf_counter() - start
        self.frames += 1
        self.hardware_frames += int(self.decoder.codec.is_hwaccel)
        self.pixel_bytes += layout.row_bytes * layout.height
        return len(access_unit)

    def close(self):
        self.decoder = None
        self.reformatter = None
        self.closed = True
