"""Exercise the stock installer CRC and phase dispatch in RAM."""
import argparse
from configparser import ConfigParser
from hashlib import md5, sha256
import json
from pathlib import Path
from struct import pack, unpack, unpack_from

import pefile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SP)

repo = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, default=repo / 'firmware/original')
parser.add_argument('--candidate', type=Path, help='Optional APP archive to check in RAM')
parser.add_argument('--candidate-manifest', type=Path, help='Bench install.crc for the supplied APP archive')
parser.add_argument('--installed-model', type=Path,
                    help='Run only the native model parser and gate with the actual installed model file')
args = parser.parse_args()
if args.candidate_manifest and not args.candidate:
    parser.error('--candidate-manifest requires --candidate')
installer = (args.source / 'install.exe').read_bytes()
manifest = (args.source / 'GD13MY/install.crc').read_bytes()
assert sha256(installer).hexdigest() == 'cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a'
pe = pefile.PE(data=installer)
base = pe.OPTIONAL_HEADER.ImageBase
scratch = 0x800000
frame = scratch + 0x8000


def machine():
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, pe.OPTIONAL_HEADER.SizeOfImage)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(scratch, 0x10000)
    cpu.reg_write(UC_ARM_REG_FP, frame)
    cpu.reg_write(UC_ARM_REG_SP, frame - 0x800)
    return cpu


def result(cpu, value):
    cpu.reg_write(UC_ARM_REG_R0, value)
    cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))


def wide(cpu, pointer):
    data = bytearray()
    for offset in range(0, 256, 2):
        pair = cpu.mem_read(pointer + offset, 2)
        if pair == b'\0\0':
            return data.decode('utf-16le')
        data.extend(pair)
    raise ValueError('Unterminated OEM string')


def native_model_gate(installed_data, package_data):
    cpu = machine()
    state, name, source, slot = scratch + 0x6000, scratch + 0x300, scratch + 0x380, scratch + 0x400
    files = {name: installed_data, source: package_data}
    stream = None
    remaining = b''

    def stdio(cpu, pc, _size, _data):
        nonlocal stream, remaining
        r0 = cpu.reg_read(UC_ARM_REG_R0)
        if pc == 0x39a40:  # fopen
            stream = r0 if r0 in files else None
            remaining = files.get(r0, b'')
            result(cpu, stream or 0)
        elif pc == 0x39a20:  # fgets
            assert cpu.reg_read(UC_ARM_REG_R2) == stream
            limit = cpu.reg_read(UC_ARM_REG_R1) - 1
            line_end = remaining.find(b'\n')
            length = min(limit, len(remaining) if line_end < 0 else line_end + 1)
            if length:
                cpu.mem_write(r0, remaining[:length] + b'\0')
            remaining = remaining[length:]
            result(cpu, r0 if length else 0)
        elif pc == 0x399f0:  # strchr
            data = bytes(cpu.mem_read(r0, 32)).split(b'\0', 1)[0]
            index = data.find(bytes([cpu.reg_read(UC_ARM_REG_R1)]))
            result(cpu, 0 if index < 0 else r0 + index)
        elif pc == 0x39a30:  # fclose
            assert r0 == stream
            stream = None
            result(cpu, 0)
        elif pc == 0x1b89c:  # Serial logging
            result(cpu, 0)

    cpu.hook_add(UC_HOOK_CODE, stdio)

    def call(address, r0, r1):
        stop = scratch + 0x4f0
        cpu.reg_write(UC_ARM_REG_LR, stop)
        cpu.reg_write(UC_ARM_REG_R0, r0)
        cpu.reg_write(UC_ARM_REG_R1, r1)
        cpu.emu_start(address, stop, count=2000)
        assert cpu.reg_read(UC_ARM_REG_PC) == stop
        return cpu.reg_read(UC_ARM_REG_R0)

    cpu.mem_write(name, b'/DiskA/Model.bin\0')
    cpu.mem_write(source, b'/DiskB/model.bin\0')
    cpu.mem_write(slot, pack('<I', source))
    assert call(0x1982c, state + 0x128, name) == 1
    cpu.mem_write(state + 0x1ba, b'\x01')
    return call(0x1d71c, state, slot)


if args.installed_model:
    installed = args.installed_model.read_bytes()
    models = {target: native_model_gate(installed, (args.source / target / 'model.bin').read_bytes())
              for target in ('GD', 'GD13MY', 'GD14MY')}
    print(json.dumps({'model_comparison_native_stdio_fixture': models}, indent=2))
    raise SystemExit


def manifest_crc(data, *, parent=False):
    expected, tail = data.split(b'\n', 1)
    expected = int(expected, 16)
    cpu = machine()
    vector, buffer = scratch + 0x100, scratch + 0x200
    cpu.mem_write(buffer, tail)
    cpu.mem_write(vector + 0x8, pack('<I', buffer + len(tail)))
    cpu.mem_write(vector + 0x10, pack('<I', buffer))
    cpu.mem_write(frame - 0x14, pack('<I', scratch + 0x4000))
    cpu.reg_write(UC_ARM_REG_R4, vector)
    verdict = {}

    def probe(_cpu, pc, _size, _data):
        if pc == 0x39a50:  # Numeric text has already been parsed by the fixture.
            result(cpu, expected)
        if pc in (0x1dd18, 0x1dd58):
            verdict.update(expected=f'{expected:08x}', computed=f'{cpu.reg_read(UC_ARM_REG_R0):08x}',
                           accepted=pc == 0x1dd58, branch=hex(pc))
            if not parent:
                cpu.emu_stop()
        if not parent:
            return
        if pc == 0x1f514:
            # Provide the manifest I/O object at the parent call site. Leave its
            # CRC call, comparison, return and outer phase routing in ARM.
            outer = cpu.reg_read(UC_ARM_REG_FP)
            cpu.mem_write(outer - 0x74, pack('<I', scratch + 0x4000))
            cpu.mem_write(outer - 0x38, pack('<I', buffer + len(tail)))
            cpu.mem_write(outer - 0x30, pack('<I', buffer))
            cpu.reg_write(UC_ARM_REG_PC, 0x1f648)
        elif pc == 0x11b0c:
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R0), pack('<I', scratch + 0x4000))
            result(cpu, 0)
        elif pc in (0x1a61c, 0x38514):
            result(cpu, 1)
        elif pc in (0x397e4, 0x19568, 0x1b89c):
            result(cpu, 0)
        elif pc in (0x1f694, 0x217d8):
            verdict['reached'] = hex(pc)
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    if parent:
        cpu.mem_write(0x59cfc, pack('<I', 2))
        cpu.reg_write(UC_ARM_REG_R5, scratch + 0x400)
    cpu.emu_start(0x20af4 if parent else 0x1dce4, 0, count=200000)
    assert verdict
    return verdict


def stock_crc32(data):
    """Run the installer CRC function with a rolling CRC over bounded RAM chunks."""
    cpu = machine()
    address, limit = scratch + 0x10000, 0x100000
    cpu.mem_map(address, limit)
    exit_pc = scratch + 0xF000
    checksum = 0
    for offset in range(0, len(data), limit):
        block = bytes(data[offset:offset + limit])
        cpu.mem_write(address, block)
        for reg, value in ((UC_ARM_REG_R0, checksum), (UC_ARM_REG_R1, address),
                           (UC_ARM_REG_R2, len(block)), (UC_ARM_REG_LR, exit_pc)):
            cpu.reg_write(reg, value)
        cpu.emu_start(0x3F074, exit_pc, count=32 * len(block) + 1000)
        assert cpu.reg_read(UC_ARM_REG_PC) == exit_pc
        checksum = cpu.reg_read(UC_ARM_REG_R0)
    return f'{checksum:08x}'


def file_crc_compare(expected, observed):
    cpu = machine()
    row, crc_address = scratch + 0x100, scratch + 0x200
    cpu.mem_write(row + 0xC, pack('<II', crc_address, 1))
    cpu.mem_write(crc_address, pack('<I', int(expected, 16)))
    for reg, value in ((UC_ARM_REG_R4, row), (UC_ARM_REG_R5, int(observed, 16)),
                       (UC_ARM_REG_R6, scratch + 0x300), (UC_ARM_REG_R8, 0)):
        cpu.reg_write(reg, value)
    reached = []

    def stop_at_comparison_branch(_, pc, _size, _data):
        if pc in (0x1E5E8, 0x1E64C):
            reached.append(hex(pc))
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, stop_at_comparison_branch)
    cpu.emu_start(0x1E5C4, 0, count=30)
    assert len(reached) == 1
    return reached[0]


def startup_phase(module, marker_present):
    """Run stock phase selection with a module name, marker attributes and empty command line."""
    cpu = machine()
    cpu.reg_write(UC_ARM_REG_R7, scratch + 0x400)
    marker = scratch + 0x1000
    cpu.mem_write(marker, ('/DiskA/install.a' + '\0').encode('utf-16-le'))

    def hook(_, pc, _size, _data):
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == 0x387b4:  # GetModuleFileNameW
            cpu.mem_write(b, (module + '\0').encode('utf-16-le'))
            result(cpu, len(module))
        elif pc == 0x39834:  # five-character path prefix comparison
            result(cpu, int(wide(cpu, a)[:c].casefold() != wide(cpu, b)[:c].casefold()))
        elif pc == 0x13f10:  # path formatter
            assert wide(cpu, c) == '/install.a'
            cpu.mem_write(a, pack('<I', marker))
            result(cpu, a)
        elif pc == 0x38754:  # GetFileAttributesW
            assert a == marker
            result(cpu, 0x20 if marker_present else 0xffffffff)
        elif pc == 0x38514:  # temporary string reference count
            result(cpu, 1)

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x1c4b0, 0x1c5b8, count=150)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x1c5b8
    return unpack('<I', cpu.mem_read(0x59cfc, 4))[0]


def reset_handoff(reset_mode, send_ok):
    """Observe stock handoff choices with transport and OS calls recorded in memory."""
    cpu = machine()
    state, end = scratch + 0x400, scratch + 0xf000
    cpu.reg_write(UC_ARM_REG_R0, state)
    cpu.reg_write(UC_ARM_REG_LR, end)
    cpu.mem_write(state + 0x1b0, pack('<I', reset_mode))
    calls = []

    def hook(_, pc, _size, _data):
        if pc in (0x1b89c, 0x385e4):  # log and Sleep
            result(cpu, 0)
        elif pc == 0x1d82c:
            calls.append(hex(cpu.reg_read(UC_ARM_REG_LR) - 4))
            result(cpu, int(send_ok))
        elif pc == 0x387f4:  # KernelIoControl
            calls.append(hex(cpu.reg_read(UC_ARM_REG_R0)))
            result(cpu, 1)

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x204cc, end, count=150)
    assert cpu.reg_read(UC_ARM_REG_PC) == end
    return calls, cpu.reg_read(UC_ARM_REG_R0)


def recovery_command(token):
    """Exercise stock option parsing and phase selection after OS tokenization."""
    cpu = machine()
    context, argv, text = scratch + 0x400, scratch + 0x500, scratch + 0x600
    option, phase = frame - 0x244, scratch + 0x700
    exit_pc = scratch + 0xF000
    cpu.mem_write(context + 0x44, pack('<I', text))
    cpu.mem_write(text, (token + '\0').encode('utf-16-le'))
    cpu.mem_write(argv, pack('<I', text))
    cpu.mem_write(option, pack('<I', 0x498C4))
    cpu.mem_write(phase, pack('<I', 2))
    for reg, value in ((UC_ARM_REG_R0, context), (UC_ARM_REG_R1, option), (UC_ARM_REG_LR, exit_pc)):
        cpu.reg_write(reg, value)

    def hook(_, pc, _size, _data):
        a, b = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1))
        if pc == 0x39690:
            result(cpu, len(wide(cpu, a)))
        elif pc == 0x3948C:
            assert a == text
            cpu.mem_write(b, pack('<I', 1))
            result(cpu, argv)
        elif pc == 0x39A00:
            result(cpu, int(wide(cpu, a).casefold() != wide(cpu, b).casefold()))
        elif pc == 0x389C4:
            result(cpu, 0)

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x26E00, exit_pc, count=200)
    assert cpu.reg_read(UC_ARM_REG_PC) == exit_pc
    cpu.reg_write(UC_ARM_REG_R4, phase)
    cpu.emu_start(0x1C58C, 0x1C5B0, count=20)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x1C5B0
    return {'option': unpack('<I', cpu.mem_read(option + 0x18, 4))[0],
            'phase': unpack('<I', cpu.mem_read(phase, 4))[0]}


def dispatch(mode, checksum_ok):
    cpu = machine()
    cpu.mem_write(0x59cfc, pack('<I', mode))
    cpu.reg_write(UC_ARM_REG_R5, scratch + 0x400)
    trace = []

    def probe(_cpu, pc, _size, _data):
        if pc == 0x1f4e4:
            trace.append('verify_dispatch')
            if mode == 2:
                # The original phase gate receives the measured CRC outcome.
                result(cpu, int(checksum_ok))
        elif pc == 0x1f830:
            trace.append('verify_bypassed_in_this_phase')
        elif pc in (0x1f3f0, 0x1cad8, 0x19568):
            trace.append(hex(pc))
            result(cpu, 1)
        elif pc in (0x204cc, 0x20b8c, 0x217d8, 0x217dc):
            trace.append(hex(pc))
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x20af4, 0x217e0, count=400)
    assert trace[-1] in ('0x204cc', '0x20b8c', '0x217d8', '0x217dc')
    return trace


def app_format_branch(mode, enabled):
    cpu = machine()
    cpu.mem_write(0x59cfc, pack('<I', mode))
    section_and_key = {}
    trace = []

    def probe(_cpu, pc, _size, _data):
        if pc == 0x13ff4:
            result(cpu, 1)
        elif pc == 0x12b18:
            destination, string = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1))
            data = b''.join(bytes(cpu.mem_read(string + i, 2)) for i in range(0, 12, 2))
            section_and_key[f'{destination-frame:#x}'] = data.decode('utf-16le').split('\0')[0]
            cpu.mem_write(destination, pack('<I', string))
            result(cpu, destination)
        elif pc == 0x13270:
            result(cpu, enabled)
        elif pc == 0x38514:
            result(cpu, 1)
        elif pc in (0x143e8, 0x14404, 0x144ac):
            trace.append(hex(pc))
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x143c0, 0x144c0, count=160)
    assert trace
    return {'reached': trace[0], 'ini': section_and_key}


def app_header_gate(header, *, check_format=False):
    cpu = machine()
    buffer = scratch + 0x1000
    cpu.mem_write(buffer, header)
    cpu.reg_write(UC_ARM_REG_R6, buffer)
    cpu.reg_write(UC_ARM_REG_LR, len(header))
    if check_format:
        cpu.reg_write(UC_ARM_REG_R8, 0x4DA20)
        cpu.mem_write(frame - 0x3C, pack('<I', len(header)))
    trace, hashed = [], []

    def probe(_cpu, pc, _size, _data):
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc in (0x17b10, 0x17b98, 0x17c10):
            trace.append(hex(pc))
            cpu.emu_stop()
        elif pc == 0x386b4:  # CryptAcquireContextW
            cpu.mem_write(a, pack('<I', 1))
            result(cpu, 1)
        elif pc == 0x386a4:  # CryptCreateHash
            assert b == 0x8003  # CALG_MD5
            destination, = unpack('<I', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 4))
            cpu.mem_write(destination, pack('<I', 2))
            result(cpu, 1)
        elif pc == 0x38694:  # CryptHashData
            hashed.append(bytes(cpu.mem_read(b, c)))
            result(cpu, 1)
        elif pc == 0x38674:  # CryptGetHashParam
            assert b == 2
            cpu.mem_write(c, md5(hashed[0]).digest())
            result(cpu, 1)
        elif pc in (0x38684, 0x3978c):
            result(cpu, 1)
        elif pc == 0x39804:  # memset
            cpu.mem_write(a, bytes([b & 255]) * c)
            result(cpu, a)
        elif pc == 0x399b0:  # memcmp
            result(cpu, int(cpu.mem_read(a, c) != cpu.mem_read(b, c)))

    cpu.hook_add(UC_HOOK_CODE, probe)
    try:
        cpu.emu_start(0x17b00 if check_format else 0x17b74, 0x17c20, count=4000)
    except Exception as error:
        raise RuntimeError(f'APP checksum ARM PC {cpu.reg_read(UC_ARM_REG_PC):#x}') from error
    assert len(trace) == 1 and hashed == ([] if trace[0] == '0x17b10' else [header[0x38:]])
    return trace[0]


def app_storage_case(*, special_store=False, format_error=0, mount=True, clear_protection=None):
    """Run the original helper with storage APIs doubled at their call boundary."""
    cpu = machine()
    exit_pc, root = scratch + 0xF000, scratch + 0x400
    cpu.mem_write(root, '\\DiskA\0'.encode('utf-16le'))
    cpu.reg_write(UC_ARM_REG_R1, root)
    cpu.reg_write(UC_ARM_REG_LR, exit_pc)
    trace = []

    def hook(_, pc, _size, _data):
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        value = 0
        if pc == 0x39804:
            cpu.mem_write(a, bytes([b & 255]) * c)
            value = a
        elif pc == 0x12BC0:
            trace.append(['resolve_volume', wide(cpu, b)])
            assert b == root
            cpu.mem_write(c, pack('<I', 51))
            if clear_protection is not None:
                partinfo = unpack('<I', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 4))[0]
                cpu.mem_write(partinfo + 0x120, pack('<I', 0x12))
            value = 1
        elif pc == 0x38634:
            assert a == 51
            trace.append(['open_partition', a])
            value = 52
        elif pc == 0x387D4:
            assert a == 52
            trace.append(['set_partition_attributes', a, b])
            value = int(clear_protection)
        elif pc == 0x38624:
            trace.append(['dismount_partition', a])
            value = 1
        elif pc == 0x39834:
            assert wide(cpu, b) == 'moviDISK'
            value = int(not special_store)
        elif pc in (0x38614, 0x38604):
            trace.append(['delete_partition' if pc == 0x38614 else 'create_partition', a])
            value = 1
        elif pc == 0x3EC78:
            assert a == 52
            trace.append(['format_volume_ex', a, *unpack('<5I', cpu.mem_read(b, 20))])
            value = format_error
        elif pc == 0x385F4:
            trace.append(['mount_partition', a])
            value = int(mount)
        elif pc == 0x38484:
            trace.append(['close_handle', a])
            value = 1
        elif pc == 0x13638:
            # Skip the floating-point computation used only for the log line.
            cpu.reg_write(UC_ARM_REG_PC, 0x13680)
            return
        elif pc not in (0x1103C, 0x1168C, 0x1B89C, 0x385E4, 0x3978C, 0x384B4):
            return
        result(cpu, value)

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x133E8 if clear_protection is None else 0x1ECD0, exit_pc, count=500)
    assert cpu.reg_read(UC_ARM_REG_PC) == exit_pc
    return {'result': cpu.reg_read(UC_ARM_REG_R0), 'calls': trace}


def format_store_case(accept):
    cpu = machine()
    store = scratch + 0x400
    cpu.mem_write(store, 'DSK1:\0'.encode('utf-16le'))
    cpu.reg_write(UC_ARM_REG_R6, store)
    calls = []

    def hook(_, pc, _size, _data):
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        value = 1
        if pc == 0x385B4:
            calls.append(['open_store', wide(cpu, a)])
            value = 51
        elif pc == 0x38954:
            calls.append(['dismount_store', a])
        elif pc == 0x38934:
            calls.append(['format_store', a])
            value = int(accept)
        elif pc == 0x39804:
            cpu.mem_write(a, bytes([b & 255]) * c)
            value = a
        elif pc in (0x24D24, 0x24F74):
            calls.append(['branch', hex(pc)])
            cpu.emu_stop()
            return
        elif pc not in (0x1B89C, 0x38944, 0x1103C):
            return
        result(cpu, value)

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x24C94, 0, count=100)
    assert calls == [['open_store', 'DSK1:'], ['dismount_store', 51], ['format_store', 51],
                     ['branch', '0x24d24' if accept else '0x24f74']], calls
    return calls


def component_dispatch(header_ok):
    cpu = machine()
    cpu.reg_write(UC_ARM_REG_R7, scratch + 0x400)
    reached = []

    def probe(_cpu, pc, _size, _data):
        if pc == 0x17568:
            result(cpu, 1)
        elif pc == 0x17870:
            result(cpu, int(header_ok))
        elif pc in (0x18190, 0x181b4):
            reached.append(hex(pc))
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x18180, 0x181b8, count=40)
    assert len(reached) == 1
    return reached[0]


def ini_component_flags(ini_path):
    """Run the stock install-key reads and flag stores with INI lookup supplied by the host."""
    ini = ConfigParser()
    with ini_path.open(encoding='utf-8') as stream:
        ini.read_file(stream)
    cpu = machine()
    control = scratch + 0x400
    cpu.reg_write(UC_ARM_REG_R4, control)
    cpu.reg_write(UC_ARM_REG_R6, scratch + 0x800)
    reads = {}

    def lookup(_cpu, pc, _size, _data):
        a, b, c, default = (cpu.reg_read(reg) for reg in
                            (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if pc == 0x12b18:
            cpu.mem_write(a, pack('<I', b))
            result(cpu, a)
        elif pc == 0x13270:
            section, key = (wide(cpu, unpack('<I', cpu.mem_read(ptr, 4))[0]) for ptr in (b, c))
            assert key == 'install'
            reads[section] = ini.getint(section, key, fallback=default)
            result(cpu, reads[section])
        elif pc == 0x38514:
            result(cpu, 1)

    cpu.hook_add(UC_HOOK_CODE, lookup)
    cpu.emu_start(0x1fbc0, 0x1ff08, count=400)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x1ff08
    return reads, list(cpu.mem_read(control + 0x1d2, 6))


def selected_components(flags):
    cpu = machine()
    control = scratch + 0x400
    cpu.reg_write(UC_ARM_REG_R5, control)
    cpu.mem_write(control + 0x1d2, bytes(flags))
    constructors = {0x1b460: 'BSP', 0x1b4e0: 'APP', 0x1b548: 'ACC',
                    0x1b5b0: 'MAP', 0x1b620: 'MICOM', 0x1b688: 'BLUETOOTH'}
    objects, applied = {}, []
    finished = False

    def probe(_cpu, pc, _size, _data):
        nonlocal finished
        a, b = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1))
        if pc in constructors:
            objects[a] = constructors[pc]
            result(cpu, a)
        elif pc in (0x18064, 0x184d8):
            applied.append(objects[a])
            result(cpu, 1)
        elif pc == 0x12b18:
            cpu.mem_write(a, pack('<I', b))
            result(cpu, a)
        elif pc in (0x22c1c, 0x38514, 0x1a088):
            result(cpu, 1)
        elif pc == 0x21654:
            finished = True
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x21124, 0x21658, count=2000)
    assert finished
    return applied


def write_protection_prep(map_enabled):
    cpu = machine()
    control = scratch + 0x400
    cpu.reg_write(UC_ARM_REG_R0, control)
    cpu.reg_write(UC_ARM_REG_LR, scratch)
    cpu.mem_write(control + 0x1d5, bytes([map_enabled]))
    requests = []

    def initializer_literal(pc):
        instruction, = unpack('<I', cpu.mem_read(pc, 4))
        assert instruction & 0xffff0000 in (0xe59f0000, 0xe51f0000)
        displacement = instruction & 0xfff
        address = pc + 8 + (displacement if instruction & 0x800000 else -displacement)
        return unpack('<I', cpu.mem_read(address, 4))[0]

    targets = {initializer_literal(pc + 4): wide(cpu, initializer_literal(pc))
               for pc in (0x44a04, 0x44bfc)}

    def probe(_cpu, pc, _size, _data):
        if pc == 0x1b89c:
            result(cpu, 0)
        elif pc == 0x1ecd0:
            requests.append(targets[cpu.reg_read(UC_ARM_REG_R1)])
            result(cpu, 1)

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x1f3f0, scratch, count=160)
    assert cpu.reg_read(UC_ARM_REG_R0) == 1
    return requests


def install_flag_open():
    cpu = machine()
    cpu.reg_write(UC_ARM_REG_R0, scratch + 0x400)
    path = scratch + 0x1000
    recorded = {}

    def probe(_cpu, pc, _size, _data):
        a, b, c = (cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == 0x1b89c:
            result(cpu, 0)
        elif pc == 0x13f10:
            cpu.mem_write(path, ('/DiskA' + wide(cpu, c) + '\0').encode('utf-16le'))
            cpu.mem_write(a, pack('<I', path))
            result(cpu, a)
        elif pc == 0x38654:
            disposition, = unpack('<I', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 4))
            recorded.update(path=wide(cpu, a), access=f'{b:#x}', share=c, disposition=disposition)
            cpu.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, probe)
    cpu.emu_start(0x1cad8, 0x1cb38, count=160)
    assert recorded == {'path': '/DiskA/install.a', 'access': '0xc0000000', 'share': 0, 'disposition': 2}
    return recorded


changed = bytearray(manifest)
changed[-8] ^= 1
stock_crc = manifest_crc(manifest)
corrupt_crc = manifest_crc(bytes(changed))
assert stock_crc['accepted'] and not corrupt_crc['accepted']
good = dispatch(2, stock_crc['accepted'])
bad = dispatch(2, corrupt_crc['accepted'])
apply = dispatch(1, False)
assert bad == ['verify_dispatch', '0x19568', '0x217d8']
assert good[-1] == '0x204cc'
assert apply[-1] == '0x20b8c' and 'verify_bypassed_in_this_phase' in apply
formats = {'normal_fmt_off': app_format_branch(0, 0), 'normal_fmt_on': app_format_branch(0, 1),
           'mode_1_fmt_off': app_format_branch(1, 0)}
assert [row['reached'] for row in formats.values()] == ['0x14404', '0x144ac', '0x143e8']
assert formats['normal_fmt_on']['ini'] == {'-0x54': 'format', '-0x58': 'app'}
stock_header = (args.source / 'GD13MY/APP.hdr').read_bytes()
changed_header = bytearray(stock_header)
changed_header[512] ^= 1
headers = {kind: app_header_gate(data) for kind, data in (
    ('original', stock_header), ('changed', bytes(changed_header)))}
assert headers == {'original': '0x17c10', 'changed': '0x17b98'}
dispatches = {kind: component_dispatch(pc == '0x17c10') for kind, pc in headers.items()}
assert dispatches == {'original': '0x181b4', 'changed': '0x18190'}
stages = {'app_flag_only': selected_components([0, 1, 0, 0, 0, 0]),
          'all_flags': selected_components([1] * 6)}
assert stages == {'app_flag_only': ['APP'], 'all_flags': ['BSP', 'APP', 'ACC', 'MAP', 'BLUETOOTH', 'MICOM']}
protection = {case: write_protection_prep(enabled) for case, enabled in [('map_off', 0), ('map_on', 1)]}
assert protection == {'map_off': ['/DiskA'], 'map_on': ['/DiskA', '/DiskA2']}
marker = install_flag_open()
report = {'stock_install_crc': stock_crc, 'changed_install_crc': corrupt_crc,
                  'verification_phase_success': good, 'verification_phase_failure': bad,
                  'mode_1_dispatch': apply, 'app_format_branches': formats,
                  'app_header_md5_branches': headers, 'component_after_header_check': dispatches,
                  'component_dispatch_with_injected_flags': stages,
                  'write_protection_targets': protection, 'install_flag_createfile': marker,
                  'scope': 'original CRC and ARM branches; storage not attached'}
phases = {module: [startup_phase(module, present) for present in (False, True)]
          for module in (r'\Temp\install.exe', r'\DiskB\install.exe')}
assert list(phases.values()) == [[2, 4], [2, 3]]
report['stock_phase_without_and_with_marker'] = phases
handoff = {str(mode): reset_handoff(mode, True) for mode in (0, 1, 2)}
handoff['first_send_failed'] = reset_handoff(0, False)
assert list(handoff.values()) == [(['0x20534', '0x20558'], 1), ([], 1),
                                  (['0x20534', '0x101003c'], 1), (['0x20534'], 0)]
report['reset_handoff_api_doubles'] = handoff
report['manifest_crc_native_parent'] = parent_results = {
    'stock': manifest_crc(manifest, parent=True), 'corrupt': manifest_crc(bytes(changed), parent=True)
}
assert [case['reached'] for case in parent_results.values()] == ['0x1f694', '0x217d8']
bad_format = bytearray(stock_header)
bad_format[0x20] ^= 1
report['app_archive_format_gate'] = format_gate = {
    'format_word': f'{unpack_from("<I", stock_header, 0x20)[0]:#010x}',
    'stock': app_header_gate(stock_header, check_format=True),
    'changed': app_header_gate(bytes(bad_format), check_format=True),
}
assert (format_gate['stock'], format_gate['changed']) == ('0x17c10', '0x17b10')
report['app_storage_api_doubles'] = storage = {
    'format_and_mount': app_storage_case(), 'format_error': app_storage_case(format_error=1),
    'mount_error': app_storage_case(mount=False), 'special_store': app_storage_case(special_store=True),
    'protection_clear': app_storage_case(clear_protection=True),
    'protection_error': app_storage_case(clear_protection=False),
}
assert [case['result'] for case in storage.values()] == [1, 0, 0, 1, 1, 0]
assert [row[0] for row in storage['format_error']['calls']][-3:] == [
    'format_volume_ex', 'close_handle', 'close_handle']
assert [row[0] for row in storage['special_store']['calls']][3:5] == [
    'delete_partition', 'create_partition']
report['separate_store_format_api_doubles'] = {
    'success': format_store_case(True), 'failure': format_store_case(False)
}
report['recovery_command_arm_parser'] = command = {
    token: recovery_command(token) for token in ('/emergency', 'emergency', '/normal', '/source')
}
assert list(command.values()) == [{'option': 2, 'phase': 1}, {'option': 0, 'phase': 2},
                                  {'option': 1, 'phase': 4}, {'option': 3, 'phase': 2}]
if args.candidate:
    from zlib import crc32

    candidate_header = (args.candidate / 'APP.hdr').read_bytes()
    stock_payload = (args.source / 'GD13MY/APP.spd.000').read_bytes()
    candidate_payload = (args.candidate / 'APP.spd.000').read_bytes()
    damaged_payload = bytearray(candidate_payload)
    damaged_payload[len(damaged_payload) // 2] ^= 1
    report['app_payload_stock_arm_crc32'] = checksums = {
        name: stock_crc32(data) for name, data in (
            ('stock', stock_payload), ('candidate', candidate_payload), ('damaged_candidate', damaged_payload))
    }
    assert checksums['stock'] == 'f10d17ac'
    assert checksums['candidate'] == f'{crc32(candidate_payload):08x}'
    assert checksums['damaged_candidate'] != checksums['candidate']
    report['payload_native_compare_using_stock_reference'] = payload_branches = {
        name: file_crc_compare(checksums['stock'], checksum) for name, checksum in checksums.items()
    }
    assert payload_branches == {
        name: '0x1e5e8' if checksum == checksums['stock'] else '0x1e64c'
        for name, checksum in checksums.items()
    }
    actual = app_header_gate(candidate_header)
    assert actual == '0x17c10'
    report['app_header_md5_branches']['candidate'] = actual
    if args.candidate_manifest:
        data = args.candidate_manifest.read_bytes()
        if len(data) > 0x3e00:
            raise ValueError('Manifest exceeds the ARM fixture buffer')
        parent = manifest_crc(data, parent=True)
        assert parent['reached'] == '0x1f694'
        rows = {row[0]: row[1:] for row in (line.split() for line in data.decode('ascii').splitlines()[1:])}
        ini_path = args.candidate_manifest.with_name('install.ini')
        ini = ini_path.read_bytes()
        branches = {}
        for name, blob, observed in [('APP.hdr', candidate_header, stock_crc32(candidate_header)),
                                     ('APP.spd.000', candidate_payload, checksums['candidate']),
                                     ('install.ini', ini, stock_crc32(ini))]:
            size, expected = rows[name]
            assert int(size) == len(blob)
            branches[name] = file_crc_compare(expected, observed)
            assert branches[name] == '0x1e5e8'
        damaged = file_crc_compare(rows['APP.spd.000'][1], checksums['damaged_candidate'])
        assert damaged == '0x1e64c'
        report['candidate_manifest_arm_checks'] = dict(parent=parent, files=branches, damaged=damaged)
        reads, flags = ini_component_flags(ini_path)
        applied = selected_components(flags)
        assert applied == ['APP']
        report['candidate_ini_arm_checks'] = dict(install_keys=reads, flags=flags, dispatch=applied,
                                                  scope='host INI lookup, native flag stores and component dispatch')
print(json.dumps(report, indent=2))
