"""Generate Annex B and a software oracle, then compare a captured DSP frame sequence."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import av

from verify_h264_neon_chroma import video_sample


SIZES = ('320x240', '480x272', '640x360', '800x480')


def pack_i420(frame, width, height):
    if (frame.width, frame.height, frame.format.name) != (width, height, 'yuv420p'):
        raise ValueError('unexpected reference frame layout')
    rows = []
    for plane, columns, lines in zip(frame.planes, (width, width // 2, width // 2),
                                     (height, height // 2, height // 2)):
        data = memoryview(plane)
        for row in range(lines):
            start = row * plane.line_size
            rows.append(data[start:start + columns])
    return b''.join(rows)


def prepare(output, size, frames):
    if not 2 <= frames <= 120:
        raise ValueError('use 2 to 120 frames')
    width, height = map(int, size.split('x'))
    stream = video_sample(width, height, frames, motion=True)
    with av.open(BytesIO(stream), format='h264') as container:
        pictures = [pack_i420(frame, width, height) for frame in container.decode(video=0)]
    if len(pictures) != frames or len(set(pictures)) != frames:
        raise ValueError('reference decode did not produce the expected distinct pictures')
    reference = b''.join(pictures)
    manifest = {'width': width, 'height': height, 'frames': frames, 'nominal_fps': 30,
                'stream_sha256': sha256(stream).hexdigest(),
                'reference_i420_sha256': sha256(reference).hexdigest(),
                'frames_i420_sha256': [sha256(picture).hexdigest() for picture in pictures]}
    output.mkdir()
    (output / 'input.h264').write_bytes(stream)
    (output / 'reference.i420').write_bytes(reference)
    (output / 'vector.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def pack_uyvy(frame, width, height):
    luma_size = width * height
    chroma_size = luma_size // 4
    result = bytearray(luma_size * 2)
    result[1::2] = frame[:luma_size]
    for row in range(height):
        chroma = row // 2 * (width // 2)
        start = row * width * 2
        end = start + width * 2
        result[start:end:4] = frame[luma_size + chroma:luma_size + chroma + width // 2]
        result[start + 2:end:4] = frame[luma_size + chroma_size + chroma:
                                         luma_size + chroma_size + chroma + width // 2]
    return result


def compare(folder, capture, pixel_format, pitch):
    manifest = json.loads((folder / 'vector.json').read_text(encoding='utf-8'))
    width, height, frames = (manifest[name] for name in ('width', 'height', 'frames'))
    if f'{width}x{height}' not in SIZES or not 2 <= frames <= 120:
        raise ValueError('unsupported vector geometry or frame count')
    reference = (folder / 'reference.i420').read_bytes()
    i420_size = width * height * 3 // 2
    if len(reference) != i420_size * frames or sha256(reference).hexdigest() != manifest['reference_i420_sha256']:
        raise ValueError('reference I420 checksum or byte count mismatch')
    row_bytes = width * 2 if pixel_format == 'uyvy' else 0
    if pixel_format == 'uyvy':
        pitch = row_bytes if pitch is None else pitch
        if not row_bytes <= pitch <= 16384:
            raise ValueError('UYVY pitch outside supported range')
    elif pitch is not None:
        raise ValueError('I420 capture must be tightly packed')
    capture_size = pitch * height if pixel_format == 'uyvy' else i420_size
    if capture.stat().st_size != capture_size * frames:
        raise ValueError('capture byte count differs from the expected frame count and layout')
    mismatches = []
    with capture.open('rb') as stream:
        for index in range(frames):
            expect = reference[index * i420_size:(index + 1) * i420_size]
            actual = stream.read(capture_size)
            if pixel_format == 'uyvy':
                expect = pack_uyvy(expect, width, height)
                actual = b''.join(actual[row * pitch:row * pitch + row_bytes] for row in range(height))
            if actual != expect:
                mismatches.append(index)
    return {'width': width, 'height': height, 'format': pixel_format, 'frames_checked': frames,
            'matching_frames': frames - len(mismatches), 'mismatching_display_indices': mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    generator = modes.add_parser('prepare')
    generator.add_argument('--size', choices=SIZES, required=True)
    generator.add_argument('--frames', type=int, default=4)
    generator.add_argument('--output', type=Path, required=True)
    verifier = modes.add_parser('compare')
    verifier.add_argument('vector', type=Path)
    verifier.add_argument('capture', type=Path)
    verifier.add_argument('--format', choices=('i420', 'uyvy'), required=True)
    verifier.add_argument('--pitch', type=int)
    args = parser.parse_args()
    try:
        if args.mode == 'prepare':
            result = prepare(args.output, args.size, args.frames)
        else:
            result = compare(args.vector, args.capture, args.format, args.pitch)
    except (OSError, KeyError, ValueError, av.FFmpegError) as error:
        parser.exit(2, f'{error}\n')
    print(json.dumps(result, indent=2))
    return int(bool(result.get('mismatching_display_indices')))


if __name__ == '__main__':
    raise SystemExit(main())
