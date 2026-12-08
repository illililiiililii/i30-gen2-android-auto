"""Generate and check a numbered 30-second video fixture on the PC."""

import argparse
from contextlib import nullcontext
from fractions import Fraction
import json
from pathlib import Path
from statistics import median
from time import perf_counter, sleep

DURATION = 30
FPS = 10
SIZE = (352, 240)
RGB565_LOW = bytes((((v >> 2) & 7) << 5) | (v >> 3) for v in range(256))
RGB565_HIGH = bytes((v & 0xf8) | (v >> 5) for v in range(256))
GLYPHS = dict(zip('0123456789FRAME', (
    '111101101101111', '010110010010111', '111001111100111', '111001111001111',
    '101101111001001', '111100111001111', '111100111101111', '111001010010010',
    '111101111101111', '111101111001111', '111100110100100', '110101110101101',
    '010101111101101', '101111111101101', '111100110100111',
)))


def countdown_luma(index, width, height):
    """Draw the same layout at reference clip and LCD resolutions."""
    image = bytearray([24]) * (width * height)

    def box(x, y, w, h, value):
        row = bytes([value]) * w
        for top in range(y, y + h):
            start = top * width + x
            image[start:start + w] = row

    def label(value, y, scale):
        x = (width - (len(value) * 4 - 1) * scale) // 2
        for glyph in value:
            if glyph != ' ':
                for i, bit in enumerate(GLYPHS[glyph]):
                    if bit == '1':
                        box(x + i % 3 * scale, y + i // 3 * scale, scale, scale, 225)
            x += 4 * scale

    label(f'{DURATION - index // FPS:02}', height // 8, height // 14)
    label(f'FRAME {index:03}', height * 53 // 100, height // 32)
    box(width // 10, height * 79 // 100, width * 8 // 10, height // 50, 72)
    box(width // 10 + (width * 7 // 10) * (index % FPS) // (FPS - 1),
        height * 77 // 100, width // 10, height // 15, 210)
    # White / nine frame-ID bits / black. Sample patch centres after decode.
    for slot, level in enumerate((225, *(225 if index & (1 << bit) else 32 for bit in range(9)), 32)):
        cell = width // 16
        box((slot + 2) * cell, height * 9 // 10, cell, height // 16, level)
    return image


def marker(width, height, sample):
    cell = width // 16
    y = height * 9 // 10 + height // 32
    levels = [sample((slot + 2) * cell + cell // 2, y) for slot in range(11)]
    if levels[0] - levels[-1] < 80:
        raise ValueError('No readable frame marker')
    threshold = (levels[0] + levels[-1]) // 2
    return sum(1 << bit for bit, level in enumerate(levels[1:-1]) if level > threshold)


def video_frames(width, height):
    import av

    for index in range(DURATION * FPS):
        picture = av.VideoFrame(width, height, 'yuv420p')
        luma, u, v = picture.planes
        rows = countdown_luma(index, width, height)
        padding = bytes(luma.line_size - width)
        luma.update(b''.join(rows[y:y + width] + padding for y in range(0, len(rows), width)))
        for chroma in (u, v):
            chroma.update(bytes([128]) * chroma.buffer_size)
        picture.pts = index
        picture.time_base = Fraction(1, FPS)
        yield picture


def write_clip(path, size, *, annex_b=None, format='mp4'):
    import av

    width, height = size
    options = {'muxrate': '256000'} if format == 'mpegts' else None
    with av.open(str(path), mode='w', format=format, options=options) as container:
        stream = container.add_stream('libx264', rate=FPS)
        stream.width, stream.height, stream.pix_fmt = width, height, 'yuv420p'
        stream.options = {'preset': 'veryfast', 'tune': 'zerolatency', 'profile': 'baseline',
                          'x264-params': 'bframes=0:keyint=10:scenecut=0:repeat-headers=1'}
        with annex_b.open('wb') if annex_b else nullcontext() as elementary:
            for frame in video_frames(width, height):
                for packet in stream.encode(frame):
                    if elementary is not None:
                        elementary.write(bytes(packet))
                    container.mux(packet)
            for packet in stream.encode():
                if elementary is not None:
                    elementary.write(bytes(packet))
                container.mux(packet)


def remove_dmb_access_unit_delimiters(path):
    # The .061 SPS reader keeps the previous bit buffer when skipping another
    # NAL. FFmpeg inserts an AUD before each picture when muxing MPEG-TS.
    # Keep the PES size and transport timing by writing legal Annex B padding.
    data = bytearray(path.read_bytes())
    aud = b'\0\0\0\1\x09\xf0'
    removed = 0
    for start in range(0, len(data), 188):
        flags = data[start + 3]
        if not (data[start + 1] & 0x40 and flags & 0x10):
            continue
        end = start + 188
        pes = start + (5 + data[start + 4] if flags & 0x20 else 4)
        if pes + 9 > end or data[pes:pes + 4] != b'\0\0\1\xe0':
            continue
        first_nal = pes + 9 + data[pes + 8]
        if first_nal + len(aud) <= end and data[first_nal:first_nal + len(aud)] == aud:
            data[first_nal:first_nal + len(aud)] = bytes(len(aud))
            removed += 1
    if removed != FPS * DURATION:
        raise ValueError(f'Expected one access-unit delimiter per DMB frame, found {removed}')
    path.write_bytes(data)


def rgb565_frame(index, width, height):
    # The PC LCD model consumes little-endian RGB565 without a decoder.
    luma = countdown_luma(index, width, height)
    packed = bytearray(len(luma) * 2)
    packed[::2] = luma.translate(RGB565_LOW)
    packed[1::2] = luma.translate(RGB565_HIGH)
    return bytes(packed)


def scanout_reference(paced):
    """Exercise existing RGB565 LCD capture with a synthetic raw source."""
    from gd13my_display import (CONTROL, DISPC, GFX_ATTRIBUTES, GFX_BA0, GFX_PIXEL_INC,
                                GFX_ROW_INC, GFX_SIZE, LcdDisplay)

    width, height, address = 800, 480, 0x80000000
    size = width * height * 2
    header_size = len(f'P6\n{width} {height}\n255\n')
    display = LcdDisplay()
    for register, value in ((GFX_BA0, address), (GFX_SIZE, (height - 1) << 16 | (width - 1)),
                            (GFX_ATTRIBUTES, 1 | 6 << 1), (GFX_ROW_INC, 1), (GFX_PIXEL_INC, 1),
                            (CONTROL, 1)):
        display.write(DISPC + register, 4, value)
    ids, times, delivery = [], [], []
    started = perf_counter()
    for index in range(DURATION * FPS):
        frame = rgb565_frame(index, width, height)
        if paced:
            sleep(max(0, started + index / FPS - perf_counter()))
        delivery.append(perf_counter())
        _, scanout = display.capture_rgb(lambda _address, _length: frame,
                                         lambda start, length: start == address and length == size)
        ids.append(marker(width, height, lambda x, y: scanout[header_size + (y * width + x) * 3]))
        times.append(perf_counter())
    if ids != list(range(DURATION * FPS)):
        raise ValueError('Raw LCD frame IDs are missing, duplicated or reordered')
    return {'frames': len(ids), 'missing': 0, 'paced': paced,
            'first_capture_ms': round((times[0] - delivery[0]) * 1000, 3),
            'median_capture_interval_ms': round(median(b - a for a, b in zip(times, times[1:])) * 1000, 3),
            'max_capture_interval_ms': round(max(b - a for a, b in zip(times, times[1:])) * 1000, 3),
            'median_delivery_to_capture_ms': round(median(b - a for a, b in zip(delivery, times)) * 1000, 3)}


def check_clip(path):
    import av

    frame_ids, times, pts = [], [], []
    started = perf_counter()
    with av.open(str(path)) as source:
        for frame in source.decode(video=0):
            times.append(perf_counter())
            plane = frame.planes[0]
            data = bytes(plane)
            frame_ids.append(marker(frame.width, frame.height, lambda x, y: data[y * plane.line_size + x]))
            pts.append(frame.time)
    if frame_ids != list(range(DURATION * FPS)):
        raise ValueError(f'{path.name} decoded frame IDs are missing, duplicated or reordered')
    return {'frames': len(frame_ids), 'missing': 0, 'first_ms': round((times[0] - started) * 1000, 3),
            'median_decode_interval_ms': round(median(b - a for a, b in zip(times, times[1:])) * 1000, 3),
            'last_pts_seconds': pts[-1]}


def check_arm_software(build, path):
    import av
    from verify_ce_vid1_video import Vid1

    class CountdownDecode(Vid1):
        def planar(self, context, geometry, data, *args):
            result = super().planar(context, geometry, data, *args)
            luma = self.cpu.mem_read(data, self.width * self.height)
            ids.append(marker(self.width, self.height, lambda x, y: luma[y * self.width + x]))
            return result

    ids, intervals = [], []
    parser = av.CodecContext.create('h264', 'r')
    packets = parser.parse(path.read_bytes()) + parser.parse()
    decoder = CountdownDecode(build, 'software-selected', *SIZE)
    handle = decoder.open_decoder()
    if not handle:
        raise ValueError('Could not initialize linked ARM software decoder')
    try:
        for packet in packets:
            started = perf_counter()
            decoder.send(handle, bytes(packet))
            intervals.append((perf_counter() - started) * 1000)
    finally:
        decoder.call('i30_video_close', handle)
    if ids != list(range(DURATION * FPS)) or decoder.decodes or decoder.allocations:
        raise ValueError('Unexpected ARM software frame IDs, VID1 calls or outstanding allocations')
    return {'frames': len(ids), 'missing': 0, 'first_push_ms': round(intervals[0], 3),
            'median_push_ms': round(median(intervals), 3), 'max_push_ms': round(max(intervals), 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--paced-scanout', action='store_true', help='Run the raw LCD reference at its 10 Hz cadence')
    parser.add_argument('--arm-build', type=Path, help='Check numbered frames through the linked ARM h264bsd path')
    parser.add_argument('--dmb-ts-only', action='store_true',
                        help='Generate the numbered H.264 MPEG transport-stream input for a DMB bench')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.dmb_ts_only:
        target = args.output / 'gd13my-dmb-reference.ts'
        if target.exists():
            raise FileExistsError(target)
        write_clip(target, SIZE, format='mpegts')
        remove_dmb_access_unit_delimiters(target)
        print(json.dumps({target.name: check_clip(target)}, indent=2))
        return
    dmb = args.output / 'gd13my-dmb-reference.mp4'
    elementary = args.output / 'gd13my-dmb-reference.h264'
    rear = args.output / 'gd13my-rear-display-preview.mp4'
    write_clip(dmb, SIZE, annex_b=elementary)
    write_clip(rear, (800, 480))
    results = {path.name: check_clip(path) for path in (dmb, elementary, rear)}
    results['raw_lcd_model'] = scanout_reference(args.paced_scanout)
    if args.arm_build:
        results['linked_arm_h264bsd'] = check_arm_software(args.arm_build, elementary)
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
