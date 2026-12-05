"""Compare the h264bsd chroma experiment with scalar ARM in an isolated decoder fixture."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

import av
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import (
    UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
)

import emulate_ce_usb
from build_ce_usb import prepare_h264_neon_chroma
from verify_gd13my_accel import AccelProbe, EXPERIMENTS, ROOT, SOURCE, VIDEO_API, build

NEON = 'i30_h264_chroma8_neon'
DECODE = 'h264bsdDecode'
CONVERT = 'h264bsdConvertToBGRA'
DIAGONAL = 'h264bsdInterpolateChromaHorVer'


def video_sample(width, height, frames, motion):
    encoder = av.CodecContext.create('libx264', 'w')
    encoder.width, encoder.height, encoder.pix_fmt = width, height, 'yuv420p'
    encoder.framerate, encoder.time_base = 30, Fraction(1, 30)
    encoder.options = {'preset': 'fast', 'tune': 'zerolatency', 'profile': 'baseline',
                       'x264-params': f'keyint={frames + 1}:scenecut=0:bframes=0:ref=1:subme=7'}
    packets = []
    for index in range(frames):
        frame = av.VideoFrame(width, height, 'yuv420p')
        delta = index if motion else 0
        for channel, plane in enumerate(frame.planes):
            def sample(x, y):
                return (3 * x + 5 * y + ((x // 31) ^ (y // 23)) * 37 + channel * 61) & 255

            stride = plane.line_size
            pixels = bytearray(plane.buffer_size)
            for y in range(plane.height):
                for x in range(plane.width):
                    left, top = x + delta // 2, y + delta // 2
                    if delta & 1:
                        pixels[y * stride + x] = (sample(left, top) + sample(left + 1, top) +
                                                  sample(left, top + 1) + sample(left + 1, top + 1) + 2) // 4
                    else:
                        pixels[y * stride + x] = sample(left, top)
            plane.update(pixels)
        frame.pts = index
        packets.extend(bytes(packet) for packet in encoder.encode(frame))
    packets.extend(bytes(packet) for packet in encoder.encode(None))
    return b''.join(packets)


class DecoderProbe(AccelProbe):
    def enable_neon(self):
        self.cpu.reg_write(UC_ARM_REG_C1_C0_2, 0x00f00000)
        self.cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)

    def profile(self, rvas):
        self.enable_neon()
        entries = {self.base + rva: name for name, rva in rvas.items()}
        counts = dict(total=0, decode=0, diagonal_calls=0, neon_calls=0)
        digests = []
        decode_return = None

        def measure(cpu, address, size, _context):
            nonlocal decode_return
            name = entries.get(address)
            if address == decode_return:
                decode_return = None
            if name == DECODE:
                decode_return = cpu.reg_read(UC_ARM_REG_LR)
            elif name == DIAGONAL:
                counts['diagonal_calls'] += 1
            elif name == NEON:
                counts['neon_calls'] += 1
            elif name == CONVERT:
                width, height, data = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
                digests.append(sha256(cpu.mem_read(data, width * height * 3 // 2)).hexdigest())
            counts['total'] += size // 4
            if decode_return is not None:
                counts['decode'] += size // 4

        self.cpu.hook_add(UC_HOOK_BLOCK, measure)
        report = self.verify()
        return {**counts, 'wall_ms': report['wall_ms'], 'peak_heap': report['peak_bytes'],
                'heap_allocations': report['allocations'], 'live_heap': self.live_bytes, 'i420_sha256': digests}


def measure_wall_time(binaries, stream, frames, rounds):
    times = {name: [] for name in binaries}
    order = list(binaries)
    for _ in range(rounds):
        for name in order:
            path, _ = binaries[name]
            probe = DecoderProbe(path, stream)
            probe.enable_neon()
            timing = probe.verify()
            assert timing['gdi_frames'] == frames
            times[name].append(timing['wall_ms'])
        order.reverse()
    return times


def compare(compiler, source, output, frames, rounds):
    api = {name: ordinal for ordinal, name in enumerate(VIDEO_API, 1)}
    with TemporaryDirectory(dir=output) as directory:
        scratch = Path(directory)
        # Mock imports for this fixture. These PEs are not loadable via the real ROM ABI.
        emulate_ce_usb.FORMAT = scratch / 'fixture-imports.json'
        emulate_ce_usb.FORMAT.write_text(json.dumps({'modules': {'coredll.dll': {'exports': [
            {'name': name, 'ordinal': ordinal} for name, ordinal in api.items()
        ]}}}), encoding='ascii')
        patched = prepare_h264_neon_chroma(source, scratch)
        neon = scratch / 'chroma-neon.o'
        subprocess.run([compiler, '-mcpu=cortex-a8', '-marm', '-mfpu=neon', '-mfloat-abi=softfp', '-fshort-wchar',
                        '-O3', '-c', EXPERIMENTS / 'h264_chroma_neon.c', '-o', neon], check=True)
        binaries = {
            name: build(compiler, scratch, output, api, name, VIDEO_API,
                        (SOURCE / 'ce_aa_video.c', SOURCE / 'ce_aa_video_probe.c', *sorted(tree.glob('*.c')), *extra),
                        (f'-I{tree}', '-O2'), symbols_to_keep=(DECODE, CONVERT, DIAGONAL, NEON))
            for name, tree, extra in (('scalar', source, ()), ('neon', patched, (neon,)))
        }
        results = []
        for width, height, motion in ((320, 240, False), (320, 240, True), (800, 480, True)):
            stream = video_sample(width, height, frames, motion)
            variants = {name: DecoderProbe(path, stream).profile(rvas) for name, (path, rvas) in binaries.items()}
            old, new = variants['scalar'], variants['neon']
            assert old['i420_sha256'] == new['i420_sha256'] and len(new['i420_sha256']) == frames, variants
            assert old['peak_heap'] == new['peak_heap'] and not (old['live_heap'] or new['live_heap']), variants
            assert old['diagonal_calls'] == new['diagonal_calls'], variants
            assert (0 < new['neon_calls'] < new['diagonal_calls']) if motion else not new['neon_calls'], variants
            for name, samples in measure_wall_time(binaries, stream, frames, rounds).items():
                if samples:
                    variants[name]['unprofiled_wall_ms'] = samples
                    variants[name]['unprofiled_median_ms'] = median(samples)
            results.append({'size': [width, height], 'motion': motion, 'stream_sha256': sha256(stream).hexdigest(),
                            'stream_bytes': len(stream), 'variants': variants})
            print(f'{width}x{height} motion={motion}: {new["neon_calls"]}/{new["diagonal_calls"]} NEON calls, '
                  f'decode {old["decode"]:,} → {new["decode"]:,} instructions', flush=True)
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--h264-source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frames', type=int, default=6, choices=range(3, 13))
    parser.add_argument('--timing-rounds', type=int, default=3, choices=range(0, 6),
                        help='Repeat wall-time trials without instruction hooks')
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / 'build') or output == ROOT / 'build':
        parser.error('--output must be a new folder below build/')
    source = (args.h264_source / 'src').resolve()
    if not (source / 'h264bsd_reconstruct.c').is_file():
        parser.error('Expected the existing h264bsd source tree')
    output.mkdir(parents=True, exist_ok=False)
    results = compare(args.compiler.resolve(strict=True), source, output, args.frames, args.timing_rounds)
    (output / 'report.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
