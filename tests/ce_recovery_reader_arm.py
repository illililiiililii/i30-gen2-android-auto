"""Exercise the CE PE in Unicorn with read-only COREDLL doubles. No WinCE instance."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import struct
import sys

import pefile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A8

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_ce_recovery_reader import API
from inspect_ce_pe import inspect, rom_exports

STUB, STACK, HEAP = 0x70000000, 0x10000000, 0x20000000
FAILED = 0xffffffff


def scenario(pe, imports, root, fault, expected, *, manual=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A8)
    base = pe.OPTIONAL_HEADER.ImageBase
    cpu.mem_map(base, pe.OPTIONAL_HEADER.SizeOfImage)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(STUB, 4096)
    cpu.mem_map(STACK, 65536)
    cpu.mem_map(HEAP, 256 * 1024)
    cpu.reg_write(UC_ARM_REG_SP, STACK + 65536)
    calls = Counter()
    handles, searches, allocations = {}, {}, {}
    code = None
    peak = 0
    injected = False

    def put(addr, value):
        cpu.mem_write(addr, struct.pack('<I', value))

    def string(addr):
        return bytes(cpu.mem_read(addr, 520)).decode('utf-16-le', 'replace').split('\0')[0].lower()

    def path_for(name):
        path = PureWindowsPath(name)
        prefix = ('\\', 'diskb', 'usb') if manual else ('\\', 'diskb')
        if path.parts[:len(prefix)] != prefix or '..' in path.parts:
            raise ValueError(name)
        return root.joinpath(*path.parts[len(prefix):])

    def dispatch(name, a, b, c, d):
        nonlocal peak, injected, code
        calls[name] += 1
        if name == 'GetProcessHeap':
            return 1
        if name == 'HeapAlloc':
            target = max([HEAP] + [p + ((n + 7) & ~7) for p, n in allocations.items()])
            allocations[target] = c
            peak = max(peak, sum(allocations.values()))
            cpu.mem_write(target, bytes(c))
            return target
        if name == 'HeapFree':
            del allocations[c]
            return 1
        if name == 'Sleep':
            if a != 500:
                raise ValueError('Unexpected delay')
            return 0
        if name == 'CreateFileW':
            creation, flags, template = struct.unpack('<III', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 12))
            if (b, c, d, creation, flags, template) != (0x80000000, 1, 0, 3, 0, 0):
                raise ValueError('Non-read-only request')
            key = string(a)
            if manual:
                path_for(key)  # Reject any access to DiskA or an OEM root path.
            if fault == 'no-usb' or (not manual and calls[name] == 1):
                if fault == 'no-usb':
                    injected = True
                return FAILED
            if key == r'\diska\model.bin':
                if fault == 'absent-unit':
                    injected = True
                    return FAILED
                path = root / 'model.bin'
                if fault == 'different-unit':
                    injected = True
                    path = root / 'gd14my/model.bin'
            else:
                path = path_for(key)
            handle = calls[name] + 100
            handles[handle] = path.open('rb')
            return handle
        if name == 'GetFileSize':
            put(b, 0)
            return Path(handles[a].name).stat().st_size
        if name == 'CloseHandle':
            handles.pop(a).close()
            return 1
        if name == 'SetFilePointer':
            if (b, c, d) != (0, 0, 0):
                raise ValueError('Unexpected seek')
            return handles[a].seek(0)
        if name == 'ReadFile':
            stream = handles[a]
            path = Path(stream.name)
            if path == root / 'app.spd.000' and fault == 'read-error':
                injected = True
                return 0
            if path == root / 'install.exe' and fault == 'after-archive':
                injected = True
                return 0
            data = stream.read(c)
            # Keep the entire first model line correct. Damage only the version suffix.
            if path == root / 'model.bin' and fault in ('unit-tail', 'media-tail') and calls[name] == 1:
                injected = True
                data = data[:-1] + bytes([data[-1] ^ 1])
            if ((path == root / 'app.hdr' and fault == 'bad-header') or
                    (path == root / 'app.spd.000' and fault == 'bad-payload')):
                injected = True
                data = bytes([data[0] ^ 1]) + data[1:]
            cpu.mem_write(b, data)
            put(d, len(data))
            return 1
        if name in ('FindFirstFileW', 'FindNextFileW'):
            first = name == 'FindFirstFileW'
            if first:
                folder = path_for(string(a)).parent
                a = calls[name] + 500
                entries = list(folder.iterdir())
                if fault == 'missing-file' and folder == root:
                    entries = [p for p in entries if p.name.lower() != 'app.hdr']
                    injected = True
                searches[a] = iter(entries)
            entry = next(searches[a], None)
            if not entry:
                return FAILED if first else 0
            put(b, 16 if entry.is_dir() else 0)
            cpu.mem_write(b + 40, (entry.name + '\0').encode('utf-16-le'))
            return a if first else 1
        if name == 'GetLastError':
            return 18
        if name == 'FindClose':
            del searches[a]
            return 1
        if name == 'OutputDebugStringW':
            return 0
        if name == 'ExitThread':
            code = a
            cpu.emu_stop()
            return 0
        raise ValueError(name)

    for i, symbol in enumerate(imports):
        addr = STUB + i * 4
        put(base + int(symbol['iat_rva'], 16), addr)
        put(addr, 0xe12fff1e)  # bx lr

    def hook(uc, addr, size, context):
        symbol = imports[(addr - STUB) // 4]
        value = dispatch(symbol['name'], *(uc.reg_read(UC_ARM_REG_R0 + i) for i in range(4)))
        uc.reg_write(UC_ARM_REG_R0, value)

    cpu.hook_add(UC_HOOK_CODE, hook, begin=STUB, end=STUB + 4095)
    cpu.emu_start(base + pe.OPTIONAL_HEADER.AddressOfEntryPoint, 0, timeout=240000000)
    if code != expected or handles or searches or allocations or not injected:
        raise ValueError((fault, code, expected, handles, searches, allocations, calls))
    return dict(fault=fault, exit=code, peak_heap=peak, calls=calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('rom', type=Path)
    parser.add_argument('tree', type=Path)
    parser.add_argument('--archive', action='store_true', help='Also hash and unpack the APP with ARM code')
    parser.add_argument('--manual-inventory', action='store_true')
    args = parser.parse_args()
    imports = inspect(args.reader, rom_exports(args.rom))['imports']
    api = tuple(n for n in API if not (args.manual_inventory and n == 'Sleep'))
    if tuple(item['name'] for item in imports) != api:
        raise ValueError('Unexpected API surface')
    pe = pefile.PE(data=args.reader.read_bytes())
    cases = [('no-usb', 9), ('absent-unit', 1), ('different-unit', 1),
             ('unit-tail', 1), ('missing-file', 2),
             ('bad-header', 4), ('read-error', 4)]
    if args.manual_inventory:
        cases = [('media-tail', 4), ('missing-file', 2), ('bad-header', 4), ('read-error', 4)]
    if args.archive:
        cases.extend([('bad-payload', 4), ('after-archive', 4)])
    results = [scenario(pe, imports, args.tree, *case, manual=args.manual_inventory) for case in cases]
    print(json.dumps(dict(sha256=sha256(args.reader.read_bytes()).hexdigest(), results=results), indent=2))


if __name__ == '__main__':
    main()
