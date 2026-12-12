"""Execute .061 primary partition placement in RAM, without WinCE or device access."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR)
from inspect_ce import inspect_rom, module_headers
from probe_gd13my_tfat_guard import rom_file, run_guard

ROM_SHA = '272b17f49f8c3dd9854755b25a7e6f0173bffb9b53798126c1ecb3f025f7c91e'
CODE_SHA = 'bf5b8faaea3facfec02185f8089f254f0c5551b9900a92c4533d82d38511e367'
BASE = 0xc0340000


def extract(rom):
    if sha256(rom).hexdigest() != ROM_SHA:
        raise ValueError('Expected the .061 CE kernel')
    index, read = inspect_rom(rom, include_reader=True)
    row, = (row for row in index['contents'] if row['name'].lower() == 'mspart.dll')
    _, _, sections = module_headers(row, read)
    _, rva, length, src, va, _, _ = next(s for s in sections if s[1] == 0x1000)
    code = read(src, length)[0]
    if va - rva != BASE or sha256(code).hexdigest() != CODE_SHA:
        raise ValueError('Unexpected mspart.dll ARM mapping')
    return code, rom_file(index, read, 'movidisk.dll')


def place(code, request, heads=1, track=1, flags=1, adjacent=526336, cylinder=255, empty=False):
    """Execute full RVA 2e44. Supply primary entries as after removal of APP."""
    if (not 0 < request < 1 << 32 or not 0 < heads <= 255 or not 0 < track <= 63
            or not 0 < adjacent < 1 << 31 or not 0 <= cylinder <= 255):
        raise ValueError('Invalid geometry')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE + 0x1000, 0x6000)
    cpu.mem_write(BASE + 0x1000, code)
    data = 0x20000000
    cpu.mem_map(data, 0x4000)
    store, node, other, mbr, out, stack, div, mod, stop = (
        data + n for n in (0, 0x100, 0x200, 0x400, 0x800, 0x3000, 0x3100, 0x3104, 0x3108))
    length = adjacent + 0x720000
    cpu.mem_write(store + 0x24, pack('<6I', flags, length, 512, 0, heads, track))
    if not empty:
        cpu.mem_write(store + 0x40, pack('<I', node))
        for i, (ptr, start, count, nxt) in enumerate(((node, adjacent, 0x700000, other),
                                                      (other, adjacent + 0x700000, 0x20000, 0))):
            cpu.mem_write(ptr + 0x40, pack('<QQ', start, count))
            cpu.mem_write(ptr + 0x70, pack('<I', nxt))
            cpu.mem_write(mbr + 446 + 16 * i,
                          pack('<8BII', 0, 254, 255, cylinder, 12, 254, 255, 255, start, count))
    cpu.mem_write(mbr + 510, b'\x55\xaa')
    cpu.mem_write(stack, pack('<4I', out, out + 8, out + 16, out + 24))
    cpu.mem_write(BASE + 0x6034, pack('<II', mod, div))
    events = []

    def leaf(uc, pc, _size, _user):
        r0, r1, r2, r3 = (uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if pc == BASE + 0x2cec:
            if (r0, r1, r2, r3) != (store, 0, 0, 1):
                raise ValueError('Unexpected media read request')
            dest, = unpack_from('<I', uc.mem_read(uc.reg_read(UC_ARM_REG_SP) + 4, 4))
            uc.mem_write(dest, pack('<I', mbr))
            uc.reg_write(UC_ARM_REG_R0, 1)
            events.append('mbr')
        elif pc in (div, mod):
            a, b = r0 | r1 << 32, r2 | r3 << 32
            q, r = divmod(a, b)
            result = q if pc == div else r
            uc.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
            uc.reg_write(UC_ARM_REG_R1, result >> 32)
        elif pc == BASE + 0x515c:
            events.append(f'error {r0}')
        elif pc != BASE + 0x512c or r0 != mbr:
            raise ValueError('Unexpected external call')
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    for address in (BASE + 0x2cec, BASE + 0x512c, BASE + 0x515c, div, mod):
        cpu.hook_add(UC_HOOK_CODE, leaf, begin=address, end=address)
    for reg, val in ((UC_ARM_REG_R0, store), (UC_ARM_REG_R1, request), (UC_ARM_REG_R2, 0),
                     (UC_ARM_REG_R3, 0), (UC_ARM_REG_SP, stack), (UC_ARM_REG_LR, stop)):
        cpu.reg_write(reg, val)
    cpu.emu_start(BASE + 0x2e44, stop, count=1800)
    if cpu.reg_read(UC_ARM_REG_PC) != stop or cpu.reg_read(UC_ARM_REG_SP) != stack:
        raise ValueError('Placement routine failed to return')
    ok = cpu.reg_read(UC_ARM_REG_R0)
    start, ebr, size = unpack_from('<QQQ', cpu.mem_read(out + 8, 24))
    return dict(ok=ok, start=start, size=size, ebr=ebr, events=events)


def matrix(code, driver):
    cases = []
    for request, options, expect in [
        *((n, {}, (1, 1, n - 1)) for n in
          (1, 2, 15, 16, 17, 524288, 524287, 524286, 524285, 524284, 526336)),
        (526337, {}, (0, 0, 526337)),
        (524288, {'adjacent': 524287}, (0, 0, 524288)),
        (524288, {'adjacent': 524288}, (1, 1, 524287)),
        (524288, {'cylinder': 1}, (0, 0, 524288)),
        (524288, {'cylinder': 2}, (1, 1, 524287)),
        (524288, {'empty': True}, (1, 1, 524288)),
        (524288, {'flags': 5}, (1, 1, 524287)),
        (524288, {'heads': 16, 'track': 63}, (0, 0, 524288)),
        (500000, {'heads': 16, 'track': 63}, (1, 63, 499968)),
        (500000, {'heads': 16, 'track': 63, 'flags': 3}, (1, 63, 500913)),
    ]:
        result = place(code, request, **options)
        if (result['ok'], result['start'], result['size']) != expect or result['ebr']:
            raise ValueError(f'Placement diverged: {request}, {options}, {result}')
        cases.append(dict(request=request, options=options, **result))
    spans = [(4098, 4113), (0x81002, 0x81011), (0xcd002, 0xcd041)]
    for first, last in spans:
        for lba in range(first - 1, last + 2):
            expected = '0x800003ec' if first <= lba <= last else 'continued'
            if run_guard(driver, lba, bytes(512)) != expected:
                raise ValueError(f'Unexpected native ordinary-sector decision at {lba}')
    return {'placement': cases, 'ordinary_sector_rejections': spans}


def bench_layout(rom, stock):
    """Create a PC control in RAM. Preserve original MBR, protected bytes and both allocation tables."""
    from struct import pack_into
    from probe_gd13my_boot_records import fat_boot_test
    from probe_gd13my_tfat_layout import formatter_text, run_formatter

    if (sha256(rom).hexdigest() != ROM_SHA or sha256(stock).hexdigest() !=
            'fbc28c58aafc216463b8cc248d213cd60b5de13e5a3dbb329776256a4adc73db'):
        raise ValueError('Expected the .061 kernel and pristine compact PC stock fixture')
    index, read = inspect_rom(rom, include_reader=True)
    # Initial reserve is a test parameter, not an observed setting of the head unit.
    sizing = run_formatter(*formatter_text(index, read), 524288, 512, 1, 3072, 2)
    if (sizing['reserved'], sizing['sectors_per_fat'], sizing['metadata_sectors']) != (3072, 4608, 12288):
        raise ValueError('Unexpected k.fatutil.dll sizing')
    start = 2048 * 512
    size = 524288
    old_data = start + (32 + 2 * 4065) * 512
    new_data = start + sizing['metadata_sectors'] * 512
    used_bytes = len(stock) - new_data
    if any(stock[old_data + used_bytes:]):
        raise ValueError('Compaction would lose data')
    control = bytearray(len(stock))
    control[:start + 32 * 512] = stock[:start + 32 * 512]
    protected = slice(4098 * 512, 4114 * 512)
    control[protected] = stock[protected]
    control[new_data:] = stock[old_data:old_data + used_bytes]
    for i in range(2):
        src = start + (32 + i * 4065) * 512
        dst = start + (3072 + i * 4608) * 512
        entries = size - sizing['metadata_sectors'] + 2
        if any(stock[src + entries * 4:src + 4065 * 512]):
            raise ValueError('Compaction would discard allocated clusters')
        control[dst:dst + 4065 * 512] = stock[src:src + 4065 * 512]
        boot = start + i * 6 * 512
        pack_into('<H', control, boot + 14, 3072)
        pack_into('<I', control, boot + 36, 4608)
        # Invalidate stale PyFatFS free-count and next-free hints in both FSInfo sectors.
        pack_into('<II', control, boot + 512 + 488, 0xffffffff, 0xffffffff)
    exfat, = (r for r in index['contents'] if r['name'].lower() == 'exfat.dll')
    _, _, sections = module_headers(exfat, read)
    size, _, raw, source, address, _, _ = next(s for s in sections if s[1] == 0x1000)
    text = read(source, min(raw, size))[0]
    if (control[:start] != stock[:start] or control[protected] != stock[protected]
            or not fat_boot_test(address, text, bytes(control[start:start + 512]))
            or fat_boot_test(address, text, bytes(control[start:start + 510]) + bytes(2))):
        raise ValueError('Unsafe fixture or failed stock FAT recognition control')
    return control, sizing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    parser.add_argument('--stock', type=Path, help='Original .061 compact synthetic stock-diska.img')
    parser.add_argument('--control', type=Path, help='New PC-only .img control file, never a deployment input')
    args = parser.parse_args()
    if bool(args.stock) != bool(args.control):
        parser.error('--control requires --stock and vice versa')
    rom = args.kernel.read_bytes()
    result = matrix(*extract(rom))
    if args.stock:
        if args.control.suffix.lower() != '.img':
            parser.error('Use an unused .img path for the PC control')
        data, sizing = bench_layout(rom, args.stock.read_bytes())
        with args.control.open('xb') as out:
            out.write(data)
        result.update(pc_control_sha256=sha256(data).hexdigest(), sizing=sizing)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
