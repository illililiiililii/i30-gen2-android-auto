"""Build isolated ARM probes and verify mock acceleration with Unicorn."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import av
from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE

from build_ce_minimal import IMAGE_BASE, ROOT, import_assembly, native_sections, pe_image, rom_exports
from verify_ce_uyvy_staging import StagingProbe

SIZES = ((320, 240), (480, 272), (640, 360), (800, 480))
SOURCE = ROOT / 'src/ce'
EXPERIMENTS = SOURCE / 'experiments'
EXIT_API = ('OutputDebugStringW', 'ExitThread')
HEAP_API = ('GetProcessHeap', 'HeapAlloc', 'HeapFree')
VIDEO_API = (*EXIT_API, *HEAP_API, 'CreateFileW', 'ReadFile', 'CloseHandle',
             'GetDC', 'ReleaseDC', 'StretchDIBits')
OVERLAY_SOURCES = (EXPERIMENTS / 'ce_aa_uyvy_overlay.c', EXPERIMENTS / 'ce_aa_overlay_mock.c')


def build(compiler, scratch, output, exports, name, api, sources, flags=(), *,
          symbols_to_keep=('present_surface',)):
    # The local import whitelist contains only the existing WinCE fixture APIs.
    assembly = scratch / 'ce_api.S'
    assembly.write_text(import_assembly(exports, api), encoding='ascii')
    elf = scratch / f'{name}.elf'
    subprocess.run([compiler, '-march=armv4t', '-marm', '-Os', '-ffreestanding', '-fshort-wchar',
                    '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables',
                    '-ffunction-sections', '-fdata-sections', '-nostdlib', '-static',
                    f'-Wl,--gc-sections,-T,{SOURCE / "ce_minimal.ld"}', '-o', elf, *flags,
                    assembly, *sources, '-lc', '-lgcc'], check=True, cwd=scratch, timeout=90)
    target = output / f'{name}.exe'
    target.write_bytes(pe_image(*native_sections(elf), api=api))
    with elf.open('rb') as stream:
        symbols = ELFFile(stream).get_section_by_name('.symtab')
        rvas = {symbol.name: symbol['st_value'] - IMAGE_BASE for symbol in symbols.iter_symbols()
                if symbol.name in symbols_to_keep}
    return target, rvas


class AccelProbe(StagingProbe):
    instruction_limit = 1_000_000_000
    timeout_us = 120_000_000

    def __init__(self, path, stream=b'', *, surface_size=0, deny=False):
        super().__init__(path, stream)
        self.surface_size = surface_size
        self.deny = deny
        self.released = {}
        self.frames = 0
        self.logs = []
        self.file_open = False

    def CreateFileW(self, *args):
        result = super().CreateFileW(*args)
        assert not self.file_open
        self.file_open = True
        return result

    def CloseHandle(self, handle, *_):
        assert handle == 1 and self.file_open
        self.file_open = False
        return 1

    def HeapAlloc(self, heap, flags, size, *_):
        assert heap == 1 and not flags
        if size == self.surface_size and self.deny:
            return 0
        reusable = self.released.get(size)
        if reusable:
            address = reusable.pop()
            self.allocations[address] = size
            self.alloc_count += 1
            self.live_bytes += size
            self.peak_bytes = max(self.peak_bytes, self.live_bytes)
        else:
            address = super().HeapAlloc(heap, flags, size)
        if size == self.surface_size:
            self.cpu.mem_write(address, b'\xa5' * size)
        return address

    def HeapFree(self, heap, flags, address, *_):
        size = self.allocations[address]
        if size == self.surface_size:
            self.surface = bytes(self.cpu.mem_read(address, size))
        self.released.setdefault(size, []).append(address)
        return super().HeapFree(heap, flags, address)

    def OutputDebugStringW(self, message, *_):
        self.logs.append(self.text(message).strip())
        return 0

    def count_presentation(self, *_):
        self.frames += 1

    def verify(self, present_rva=None):
        if present_rva is not None:
            address = self.base + present_rva
            self.cpu.hook_add(UC_HOOK_CODE, self.count_presentation, begin=address, end=address)
        before = perf_counter()
        self.run(self.pe.OPTIONAL_HEADER.AddressOfEntryPoint)
        elapsed = perf_counter() - before
        assert self.status == 0 and not self.allocations and not self.live_bytes and not self.file_open, (
            self.status, self.logs, self.live_bytes, self.file_open)
        return {
            'wall_ms': round(elapsed * 1000, 3), 'overlay_frames': self.frames,
            'gdi_frames': len(self.blits), 'allocations': self.alloc_count, 'peak_bytes': self.peak_bytes,
            'emulated_frames_per_second': round((len(self.blits) + self.frames) / elapsed, 2),
            'logs': self.logs,
        }


def video_sample(width, height, frames):
    codec = av.CodecContext.create('libx264', 'w')
    codec.width, codec.height, codec.pix_fmt = width, height, 'yuv420p'
    codec.framerate, codec.time_base = 30, Fraction(1, 30)
    codec.options = {'preset': 'ultrafast', 'tune': 'zerolatency', 'profile': 'baseline'}
    frame = av.VideoFrame(width, height, 'yuv420p')
    for plane, value in zip(frame.planes, (81, 90, 240)):
        plane.update(bytes([value]) * plane.buffer_size)
    packets = []
    for pts in range(frames):
        frame.pts = pts
        packets.extend(bytes(packet) for packet in codec.encode(frame))
    packets.extend(bytes(packet) for packet in codec.encode(None))
    return b''.join(packets)


def compare_video(base, overlay, rva, width, height, frames):
    stream = video_sample(width, height, frames)
    row = bytes((90, 81, 240, 81)) * (width // 2)
    pitch = len(row) + 32
    surface = pitch * height
    results = {}
    for mode, path in (('bgra', base), ('uyvy_mock', overlay), ('forced_gdi', overlay)):
        probe = AccelProbe(path, stream, surface_size=surface if path == overlay else 0,
                           deny=mode == 'forced_gdi')
        results[mode] = probe.verify(rva if mode == 'uyvy_mock' else None)
        if mode == 'uyvy_mock':
            assert probe.frames == frames and not probe.blits, (width, height, mode, results[mode])
            assert probe.surface == (row + b'\xa5' * 32) * height, (width, height, 'UYVY bytes')
        else:
            assert len(probe.blits) == frames and probe.surface is None, (width, height, mode, results[mode])
            for _, pixel in probe.blits:
                assert pixel[:3] == bytes((0, 0, 255)), (width, height, mode, pixel)
    return {'size': [width, height], 'nominal_fps': 30, 'frames': frames, 'modes': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True, type=Path)
    parser.add_argument('--h264-source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path, help='New directory below build/')
    parser.add_argument('--frames', type=int, default=3, help='1–30 synthetic frames per resolution')
    args = parser.parse_args()
    output = args.output.resolve()
    build_root = (ROOT / 'build').resolve()
    if not output.is_relative_to(build_root) or output == build_root or output.exists():
        parser.error('--output must be a new directory below build/')
    if not 1 <= args.frames <= 30:
        parser.error('--frames must be from 1 to 30')
    compiler = args.compiler.resolve(strict=True)
    decoder = args.h264_source.resolve(strict=True)
    headers = decoder / 'src'
    if not (headers / 'h264bsd_decoder.h').is_file() or not (decoder / 'LICENSE.md').is_file():
        parser.error('Expected a local h264bsd source tree with its license')
    output.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'ARMv4T Unicorn, in-process mocks and software H.264 only'}
    exports = rom_exports()
    with TemporaryDirectory(prefix='p1-', dir=output) as work:
        scratch = Path(work)
        dsp, _ = build(compiler, scratch, output, exports, 'i30-dsp-h264-mock', (*EXIT_API, *HEAP_API),
                       (EXPERIMENTS / 'ce_dsp_h264_probe.c',))
        display, _ = build(compiler, scratch, output, exports, 'i30-ddraw-uyvy-mock', (*EXIT_API, *HEAP_API),
                           (EXPERIMENTS / 'ce_ddraw_uyvy_probe.c', *OVERLAY_SOURCES))
        report['dsp_diagnostic'] = AccelProbe(dsp).verify()
        report['ddraw_diagnostic'] = AccelProbe(display).verify()
        units = (SOURCE / 'ce_aa_video.c', SOURCE / 'ce_aa_video_probe.c', *sorted(headers.glob('*.c')))
        includes = (f'-I{headers}',)
        base, _ = build(compiler, scratch, output, exports, 'i30-video-bgra-baseline', VIDEO_API, units, includes)
        overlay, symbols = build(compiler, scratch, output, exports, 'i30-video-uyvy-mock', VIDEO_API,
                                 (*units, *OVERLAY_SOURCES),
                                 (*includes, '-DI30_VIDEO_UYVY_STAGING', '-DI30_VIDEO_DDRAW_EXPERIMENT'))
        report['video'] = []
        for width, height in SIZES:
            report['video'].append(compare_video(base, overlay, symbols['present_surface'],
                                                 width, height, args.frames))
            print(f'{width}x{height}: BGRA, mock UYVY and forced GDI passed', flush=True)
    shutil.copyfile(decoder / 'LICENSE.md', output / 'h264bsd-LICENSE.md')
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(output / 'report.json')


if __name__ == '__main__':
    main()
