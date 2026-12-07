"""Exercise the compiled CE6 DirectDraw provider with SDK-layout COM doubles."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

import pefile
from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_R1

from emulate_ce_usb import Machine, RAM


WINDOW = 11
DRAW, PRIMARY, OVERLAY = (RAM + offset for offset in (0x100, 0x200, 0x300))
GEOMETRY, I420, SURFACE = (RAM + offset for offset in (0x1000, 0x1100, 0x1200))
SURFACE_LOST = 0x887601C2
STILL_DRAWING = 0x8876021C
FAILED = 0x80004005


class DirectDraw(Machine):
    def __init__(self, path):
        super().__init__(path)
        imports = next(item for item in self.pe.DIRECTORY_ENTRY_IMPORT if item.dll.lower() == b'ddraw.dll')
        create, = imports.imports
        self.put(create.address, self.hook('create_draw'))
        # Slots and descriptor fields come from the CE 6.0 ARMv4I ddraw.h.
        self.com(DRAW, {2: 'release', 5: 'create_surface', 17: 'cooperative'})
        self.com(PRIMARY, {2: 'release'})
        self.com(OVERLAY, {2: 'release', 19: 'lock', 26: 'unlock', 27: 'update'})
        self.exports = {symbol.name.decode(): symbol.address for symbol in self.pe.DIRECTORY_ENTRY_EXPORT.symbols}
        self.safety = self.hook('safe')
        self.safe_to_present = True
        self.lose_surface = self.bad_pitch = self.bad_unlock = self.reject_show = self.preempt = False
        self.short_surface = self.reject_overlay = False
        self.reject_key = False
        self.key_paints = 0
        self.busy = False
        self.objects = set()
        self.lifecycle = []
        self.width, self.height, self.pitch = 4, 2, 12
        self.surface = SURFACE
        self.cpu.mem_write(GEOMETRY, struct.pack('<6I', 4, 2, 0, 0, 4, 2))
        self.cpu.mem_write(I420, bytes(range(8)) + b'\x10\x11\x20\x21')
        self.cpu.mem_write(SURFACE, b'\xa5' * 24)
        setattr(self, '__rt_udiv', self.divide)

    def com(self, instance, methods):
        table = instance + 0x10
        self.put(instance, table)
        for index, name in methods.items():
            self.put(table + index * 4, self.hook(name))

    def present(self):
        return self.run(self.exports['I30DdrawPresent'], (WINDOW, GEOMETRY, I420, self.safety, 0))

    def present_status(self):
        return self.run(self.exports['I30DdrawPresentStatus'], (WINDOW, GEOMETRY, I420, self.safety, 0, 0))

    def yield_output(self):
        self.run(self.exports['I30DdrawYield'], (WINDOW,))
        assert not self.objects

    def create_draw(self, adapter, out, outer, *_):
        assert not (adapter or outer) and DRAW not in self.objects
        self.objects.add(DRAW)
        self.put(out, DRAW)
        return 0

    def cooperative(self, draw, window, flags, *_):
        assert (draw, window, flags) == (DRAW, WINDOW, 0)
        return 0

    def create_surface(self, draw, desc, out, outer, *_):
        assert draw == DRAW and not outer
        caps = self.word(desc + 100)
        if caps == 0x40:
            surface = PRIMARY
        else:
            assert caps == 0x110 and PRIMARY in self.objects
            assert self.word(desc + 76) == int.from_bytes(b'UYVY', 'little')
            if self.reject_overlay:
                return FAILED
            surface = OVERLAY
        assert surface not in self.objects
        self.objects.add(surface)
        self.put(out, surface)
        return 0

    def release(self, instance, *_):
        self.lifecycle.append(instance)
        self.objects.remove(instance)
        return 0

    def GetClientRect(self, window, rect, *_):
        assert window == WINDOW
        self.cpu.mem_write(rect, struct.pack('<4i', 0, 0, 800, 480))
        return 1

    def ClientToScreen(self, window, _point, *_):
        assert window == WINDOW
        return 1

    def GetDCEx(self, window, region, flags, *_):
        assert (window, region, flags) == (WINDOW, 0, 0x12)
        return 0 if self.reject_key else 1

    def CreateSolidBrush(self, color, *_):
        assert color == 0xc600ff
        return 2

    def FillRect(self, dc, rect, brush, *_):
        assert (dc, brush) == (1, 2)
        assert struct.unpack('<4i', self.cpu.mem_read(rect, 16)) == (0, 0, 800, 480)
        self.key_paints += 1
        return 1

    def DeleteObject(self, brush, *_):
        assert brush == 2
        return 1

    def ReleaseDC(self, window, dc, *_):
        assert (window, dc) == (WINDOW, 1)
        return 1

    def lock(self, instance, rect, desc, flags, event, *_):
        assert instance == OVERLAY and not (rect or event) and flags == 2
        if self.busy:
            return STILL_DRAWING
        if self.lose_surface:
            self.lose_surface = False
            return SURFACE_LOST
        layout = 14 | (0x80000 if self.short_surface else 0)
        self.cpu.mem_write(desc + 4, struct.pack('<5I', layout, self.height, self.width,
                                                 4 if self.bad_pitch else self.pitch, 0))
        self.put(desc + 32, self.surface)
        if self.short_surface:
            self.put(desc + 104, 19)
        return 0

    def unlock(self, instance, rect, *_):
        assert instance == OVERLAY and not rect
        if self.preempt:
            self.safe_to_present = False
        return FAILED if self.bad_unlock else 0

    def update(self, instance, src, primary, dst, flags, effects, *_):
        assert instance == OVERLAY and primary == PRIMARY and not effects
        if flags == 0x20:
            assert not (src or dst)
            self.lifecycle.append('hide')
            return 0
        assert flags == 0x400
        assert struct.unpack('<4i', self.cpu.mem_read(src, 16)) == (0, 0, self.width, self.height)
        assert struct.unpack('<4i', self.cpu.mem_read(dst, 16)) == (0, 0, 800, 480)
        return FAILED if self.reject_show else 0

    def safe(self, *_):
        return int(self.safe_to_present)

    def memset(self, address, byte, size, *_):
        self.cpu.mem_write(address, bytes([byte]) * size)
        return address

    def divide(self, divisor, dividend, *_):
        quotient, remainder = divmod(dividend, divisor)
        self.cpu.reg_write(UC_ARM_REG_R1, remainder)
        return quotient

    def wsprintfW(self, *_):
        return 0

    def OutputDebugStringW(self, *_):
        return 0


def verify(path):
    expected = b'\x10\x00\x20\x01\x11\x02\x21\x03' + b'\xa5' * 4
    expected += b'\x10\x04\x20\x05\x11\x06\x21\x07' + b'\xa5' * 4
    normal = DirectDraw(path)
    assert normal.present() == 1
    assert normal.cpu.mem_read(SURFACE, len(expected)) == expected
    assert normal.present() == 1 and normal.calls['create_draw'] == 1
    if normal.calls['GetDCEx']:
        assert normal.key_paints == 1 and normal.calls['ReleaseDC'] == 1
        key_failure = DirectDraw(path)
        key_failure.reject_key = True
        assert key_failure.present() == 0 and not key_failure.objects
        assert key_failure.lifecycle == ['hide', OVERLAY, PRIMARY, DRAW]
        assert key_failure.key_paints == 0
    normal.yield_output()
    assert normal.lifecycle == ['hide', OVERLAY, PRIMARY, DRAW]
    lost = DirectDraw(path)
    lost.lose_surface = True
    assert lost.present() == 1 and lost.calls['create_draw'] == 2
    lost.yield_output()
    for fault in ('bad_pitch', 'short_surface', 'bad_unlock', 'reject_show', 'preempt'):
        test = DirectDraw(path)
        setattr(test, fault, True)
        assert test.present() == 0 and not test.objects, fault
        assert test.calls['unlock'] == 1, fault
        assert test.calls['update'] == (fault == 'reject_show'), fault
        if fault in ('bad_pitch', 'short_surface'):
            assert test.cpu.mem_read(SURFACE, 24) == b'\xa5' * 24
    partial = DirectDraw(path)
    partial.reject_overlay = True
    assert partial.present() == 0 and not partial.objects
    assert partial.lifecycle == [PRIMARY, DRAW]
    denied = DirectDraw(path)
    denied.safe_to_present = False
    assert denied.present() == 0 and not denied.calls['create_draw']
    if 'I30DdrawPresentStatus' in normal.exports:
        busy = DirectDraw(path)
        assert busy.present_status() == 1
        busy.busy = True
        assert busy.present_status() == 0 and busy.lifecycle == ['hide', OVERLAY, PRIMARY, DRAW]
        assert not busy.objects
        busy.busy = False
        assert busy.present_status() == 1
        busy.yield_output()
        permanent = DirectDraw(path)
        permanent.bad_pitch = True
        assert permanent.present_status() == 0xffffffff and not permanent.objects
        preempted = DirectDraw(path)
        preempted.preempt = True
        assert preempted.present_status() == 0 and not preempted.calls['update'] and not preempted.objects


def verify_neon(path, build):
    dll = (build / 'i30nav.dll').read_bytes()
    manifest = json.loads((build / 'abi.json').read_bytes())['i30nav.dll']
    assert sha256(dll).hexdigest() == manifest['sha256']
    base = 0x30000000
    image = pefile.PE(data=dll)
    code = image.get_memory_mapped_image(ImageBase=base)
    source, surface = 0x31000000, 0x31100000
    rng = random.Random(64)
    for coded_w, coded_h, left, top, w, h in ((24, 6, 2, 1, 14, 3), (24, 6, 2, 1, 18, 3),
                                            (800, 480, 0, 0, 800, 480)):
        test = DirectDraw(path)
        test.instruction_limit = 10_000_000
        test.timeout_us = 10_000_000
        test.cpu.mem_map(base, (len(code) + 4095) & ~4095)
        test.cpu.mem_write(base, code)
        test.cpu.reg_write(UC_ARM_REG_C1_C0_2, 0x00f00000)
        test.cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        test.cpu.mem_map(source, 2 * 1024 * 1024)
        test.width, test.height, test.pitch = w, h, w * 2 + 7
        test.surface = surface
        pixels = coded_w * coded_h
        image420 = rng.randbytes(pixels * 3 // 2)
        test.cpu.mem_write(source, image420)
        test.cpu.mem_write(GEOMETRY, struct.pack('<6I', coded_w, coded_h, left, top, w, h))
        total = test.pitch * h
        test.cpu.mem_write(surface, b'\xa5' * (total + 16))
        result = test.run(test.exports['I30DdrawPresentWithPacker'],
                          (WINDOW, GEOMETRY, source, test.safety, 0, base + manifest['neon_uyvy_rva']))
        assert result == 1
        expected = bytearray()
        for row in range(top, top + h):
            y = row * coded_w + left
            c = (row // 2) * (coded_w // 2) + left // 2
            for i in range(w // 2):
                expected.extend((image420[pixels + c + i], image420[y + i * 2],
                                 image420[pixels * 5 // 4 + c + i], image420[y + i * 2 + 1]))
            expected.extend(b'\xa5' * 7)
        assert test.cpu.mem_read(surface, total + 16) == expected + b'\xa5' * 16
        assert test.cpu.mem_read(source, len(image420)) == image420
        test.yield_output()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', type=Path)
    parser.add_argument('--staging-compiler', type=Path, help='Also exercise the ARM WM_COPYDATA sender')
    parser.add_argument('--neon-build', type=Path, help='Call the linked navigation packer through the SDK provider')
    args = parser.parse_args()
    verify(args.provider)
    print('CE ARM provider: 9 DirectDraw lifecycle scenarios passed')
    if 'I30DdrawPresentStatus' in DirectDraw(args.provider).exports:
        print('CE ARM provider status: busy/reopen, permanent rejection and mid-frame preemption passed')
    if args.neon_build:
        verify_neon(args.provider, args.neon_build)
        print('CE ARM/NEON provider callback: cropped, scalar-tail and WVGA output passed')
    if args.staging_compiler:
        from verify_gd13my_accel import AccelProbe, EXIT_API, ROOT, build, rom_exports

        with TemporaryDirectory(dir=ROOT / 'build') as folder:
            work = Path(folder)
            target, _ = build(args.staging_compiler.resolve(strict=True), work, work, rom_exports(),
                              'i30-ddraw-staging', EXIT_API, (ROOT / 'tests/test_ce_ddraw_staging.c',),
                              flags=('-Werror', '-fno-zero-initialized-in-bss'))
            AccelProbe(target).verify()
        print('CE ARM sender: I420 and UYVY staging, allocation failure, growth and fallback passed')
