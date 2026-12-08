"""Exercise stock DMB's frame handoff with ARM call doubles and an isolated lease probe."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import pefile
from pyfatfs.PyFatFS import PyFatFS
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R10, UC_ARM_REG_SP,
)

from build_gd13my_diska import PARTITION_OFFSET
from verify_gd13my_accel import AccelProbe, EXIT_API, EXPERIMENTS, ROOT, build, rom_exports


DMB_SHA256 = 'ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f'
BRIDGE_SHA256 = '4e70275cd88034a63710cf863b663fb29d863811bf717b35a9bd2e70b9f665ae'
KERNEL_TEXT_SHA256 = '8e133775c22ad86d441a1223bac02fb1dbf7ad8236e7ed169a4b85622a85873f'
REQUEST = 0x00B11C90
SURFACE_DESC = 0x0079A848
SCRATCH = 0x02000000
SURFACE = SCRATCH + 0x100
VTABLE = SCRATCH + 0x200
LOCK = SCRATCH + 0x300
UNLOCK = SCRATCH + 0x304
PIXELS = SCRATCH + 0x1000
INPUT = SCRATCH + 0x2000
FRAME = SCRATCH + 0x5000
INPUT_BYTES = 137
ERROR_STATE = SCRATCH + 0x40
RECOVERY_QUEUE = SCRATCH + 0x44
E_FAIL = 0x80004005


def stock_transport_case(pe, transport, size):
    """Run the OEM PAT/PMT and SPS parser using bytes read from the TS fixture."""
    base = pe.OPTIONAL_HEADER.ImageBase
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(SCRATCH, 0x400000)
    cpu.mem_map(0x80000000, 0x8000)  # CE ordinal thunks used by the stock image.
    heap, ret = SCRATCH + 0x10000, SCRATCH + 0x1000
    byte_index = 0

    def external(machine, address, _size, _data):
        nonlocal byte_index
        if address not in (0x43dc0, 0x45fa0, 0x460d0, 0x46180, 0x469c0, 0x469d0, 0x46a40, 0x46a50,
                           0x800007d8):
            return
        a, b, c = (machine.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        result = 0
        if address == 0x43dc0:  # The app's TS reader normally consumes the DMB DMA ring.
            chunk = transport[byte_index:byte_index + b]
            machine.mem_write(a, chunk)
            byte_index += len(chunk)
            result = len(chunk)
        elif address == 0x469c0:
            machine.mem_write(a, bytes((b & 255,)) * c)
            result = a
        elif address == 0x469d0:
            machine.mem_write(a, bytes(machine.mem_read(b, c)))
            result = a
        elif address == 0x46a40 and a <= 0x310000:
            result = heap
        elif address == 0x800007d8:
            result = b // a
        machine.reg_write(UC_ARM_REG_R0, result)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, external)
    for register, value in ((UC_ARM_REG_R0, 0), (UC_ARM_REG_R1, SCRATCH + 0x5000),
                            (UC_ARM_REG_SP, SCRATCH + 0x8000), (UC_ARM_REG_LR, ret)):
        cpu.reg_write(register, value)
    cpu.emu_start(0x4fc88, ret, count=8_000_000)
    video = struct.unpack('<3I', cpu.mem_read(0x272714, 12))
    if (cpu.reg_read(UC_ARM_REG_PC) != ret or cpu.reg_read(UC_ARM_REG_R0) != heap or
            video != (6, *size)):
        raise RuntimeError(f'The stock DMB parser reported {video}, expected H.264 at {size}')
    return {'stock_demux_entry': '0x4fc88', 'codec': 'H.264', 'width': video[1], 'height': video[2],
            'mpeg_ts_bytes_read': byte_index}


def kernel_dispatch_case(kernel_text):
    base = 0x8401C000
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x42000)
    cpu.mem_write(base + 0x1000, kernel_text)
    cpu.mem_map(SCRATCH, 0x6000)
    stack = FRAME - 0x400
    api = base + 0x2468
    entries = {}
    for caller, user_mode in (('privileged', 0), ('user', 1)):
        # Context at the final table selector, with the stock Win32 descriptor.
        cpu.mem_write(stack + 0x0C, struct.pack('<II', 40, api))
        cpu.mem_write(stack + 0x5C, bytes(4))
        cpu.mem_write(FRAME + 0x44, struct.pack('<I', user_mode))
        for reg, value in ((UC_ARM_REG_SP, stack), (UC_ARM_REG_R6, FRAME),
                           (UC_ARM_REG_R0, 0)):
            cpu.reg_write(reg, value)
        cpu.emu_start(base + 0x220F4, base + 0x22170, count=32)
        assert cpu.reg_read(UC_ARM_REG_PC) == base + 0x22170
        entries[caller] = f'{cpu.reg_read(UC_ARM_REG_R0) - base:#x}'
    assert entries == {'privileged': '0x19de0', 'user': '0x19fe8'}, entries
    return entries


def maf_stop_case(pe, reload_requested, display_active):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base = pe.OPTIONAL_HEADER.ImageBase
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(SCRATCH, 0x6000)
    read_queue = SCRATCH + 0x48
    overlay, primary, ddraw, lock_target = (SURFACE + offset for offset in (0, 4, 8, 12))
    hide, release = LOCK, LOCK + 8
    display = 0x00B11F88
    trace = []

    def put(address, value):
        cpu.mem_write(address, struct.pack('<I', value))

    def word(address):
        return struct.unpack('<I', cpu.mem_read(address, 4))[0]

    for surface in (overlay, primary, ddraw):
        put(surface, VTABLE)
    put(VTABLE + 0x6C, hide)
    put(VTABLE + 8, release)
    for offset, value in ((0x7C, ddraw), (0x80, primary), (0x84, overlay), (0x88, lock_target)):
        put(display + offset, value)
    put(0x00101554, read_queue)
    put(0x0077B3C0, reload_requested)
    put(0x000A10F0, 1)  # Branch past optional follow-up window setup.
    put(FRAME - 0x5C, 4)
    put(0x00272714, display_active)
    for reg, value in ((UC_ARM_REG_SP, FRAME - 0x200), (UC_ARM_REG_FP, FRAME),
                       (UC_ARM_REG_R10, 0x00272710), (UC_ARM_REG_R5, 0x000A10F0)):
        cpu.reg_write(reg, value)

    def hook(machine, address, size, _):
        r0, r1, r2, r3 = (machine.reg_read(reg) for reg in (
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
        ))
        result = 0
        if address == 0x9B7F0:  # ReadMsgQueue delivers the two-byte STOP payload.
            assert r0 == read_queue and r2 == 2
            machine.mem_write(r1, b'\x02\x00')
            put(r3, 2)
            trace.append('stop_message')
            result = 1
        elif address == 0x554F8:
            assert r0 == REQUEST
            trace.append('reload_call')
        elif address == 0x46470:
            assert r1 == 5
            if r0 == read_queue:
                trace.append('stop_queue_checked')
            result = 258  # The queues drained by 0x5916c are empty.
        elif address == hide:
            assert (r0, r1, r2, r3) == (overlay, 0, primary, 0)
            assert word(machine.reg_read(UC_ARM_REG_SP)) == 0x20
            trace.append('overlay_hide')
        elif address == release:
            trace.append({overlay: 'overlay_release', primary: 'primary_release',
                          ddraw: 'ddraw_release'}[r0])
            result = 1  # A surviving reference is sufficient for this test.
        elif address in (0x5CF74, 0x5D4F8):
            trace.append('display_teardown_tail' if address == 0x5CF74 else 'skip_teardown')
            machine.emu_stop()
            return
        elif address not in (0x45FA0, 0x45F80, 0x46610):
            return
        machine.reg_write(UC_ARM_REG_R0, result)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x5CF28, 0, count=1000)
    expected = ['stop_message'] + (['reload_call'] if reload_requested else []) + ['stop_queue_checked']
    if display_active:
        expected += ['overlay_hide', 'overlay_release', 'primary_release', 'ddraw_release',
                     'display_teardown_tail']
    else:
        expected.append('skip_teardown')
    assert trace == expected, trace
    assert word(0x0077B3C0) == 0
    assert [word(display + offset) for offset in (0x7C, 0x80, 0x84, 0x88)] == (
        [0, 0, 0, 0] if display_active else [ddraw, primary, overlay, lock_target]
    )
    return trace


def frame_case(pe, reply, *, video=None, packets=None):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base = pe.OPTIONAL_HEADER.ImageBase
    image = pe.get_memory_mapped_image()
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, image)
    cpu.mem_map(SCRATCH, 0x6000)
    trace = []
    input_address, surface_address, input_length = INPUT, PIXELS, INPUT_BYTES
    displayed = []
    if video is not None:
        from gd13my_vid1 import MAX_ACCESS_UNIT

        input_address, surface_address = 0x02100000, 0x02300000
        cpu.mem_map(input_address, MAX_ACCESS_UNIT)
        cpu.mem_map(surface_address, (video.layout.span_bytes + 4095) & ~4095)

    def word(addr):
        return struct.unpack('<I', cpu.mem_read(addr, 4))[0]

    def put(addr, value):
        cpu.mem_write(addr, struct.pack('<I', value))

    put(SURFACE, VTABLE)
    put(VTABLE + 0x4C, LOCK)
    put(VTABLE + 0x68, UNLOCK)
    put(0x00B12010, SURFACE)
    put(0x00272710, 6)
    put(FRAME - 0xF8, input_address)
    put(FRAME - 0xF0, input_length)
    put(FRAME - 0x10C, ERROR_STATE)
    put(0x0010158C, RECOVERY_QUEUE)
    cpu.mem_write(0x000E7348, struct.pack('<B3xH', 61, 6))
    def hook(machine, address, size, _):
        r0, r1, r2, r3 = (machine.reg_read(reg) for reg in (
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
        ))
        if address == 0x469C0:
            assert (r0, r1, r2) == (SURFACE_DESC, 0, 0x6C)
            machine.mem_write(r0, bytes(r2))
        elif address == LOCK:
            assert (r0, r1, r2, r3) == (SURFACE, 0, SURFACE_DESC, 8)
            assert word(SURFACE_DESC) == 0x6C
            put(r2 + 0x10, 704)
            put(r2 + 0x20, surface_address)
            trace.append('lock')
        elif address in (0x46230, 0x46220):
            trace.append('enter' if address == 0x46230 else 'leave')
        elif address == 0x46150:
            assert (r1, r2, r3) == (0x22080C, REQUEST, 556)
            assert [word(r2 + x) for x in (0x1C, 0x20, 0x28, 0x2C)] == [
                704, input_address, input_length, surface_address
            ]
            status = word(machine.reg_read(UC_ARM_REG_SP))
            if reply == E_FAIL:
                assert word(status) == E_FAIL
                trace.append('decode_transport_failure')
            else:
                if video is not None:
                    encoded = bytes(machine.mem_read(word(r2 + 0x20), word(r2 + 0x28)))
                    consumed = video.decode(encoded, lambda offset, pixels: machine.mem_write(
                        surface_address + offset, bytes(pixels)))
                    put(r2 + 4, 0x65)
                    put(r2 + 0x38, consumed)
                put(status, reply)
                trace.append('decode_call_return')
            machine.reg_write(UC_ARM_REG_R0, int(reply != E_FAIL))
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
            return
        elif address == UNLOCK:
            assert (r0, r1) == (SURFACE, 0)
            if video is not None:
                from gd13my_countdown import marker

                layout = video.layout
                pixels = machine.mem_read(surface_address, layout.span_bytes)
                displayed.append(marker(layout.width, layout.height,
                                        lambda x, y: pixels[y * layout.pitch + x * 2 + 1]))
            trace.append('unlock')
        elif address == 0x46200:
            assert (r0, r2, r3) == (RECOVERY_QUEUE, 8, 0xFFFFFFFF)
            assert word(r1) & 0xFFFF == 0x8003
            assert word(ERROR_STATE) == 4
            trace.append('recovery_message')
        elif address in (0x460D0, 0x45FA0):
            pass
        elif address in (0x5BA48, 0x5C3E4):
            trace.append('normal_tail' if address == 0x5BA48 else 'error_tail')
            machine.emu_stop()
            return
        else:
            return
        machine.reg_write(UC_ARM_REG_R0, 0)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    if reply == E_FAIL:
        expected = ['lock', 'enter', 'decode_transport_failure', 'enter', 'leave', 'leave']
    else:
        expected = ['lock', 'enter', 'decode_call_return', 'leave']
    expected += (['enter', 'leave', 'recovery_message', 'error_tail'] if reply
                 else ['unlock', 'normal_tail'])
    cpu.hook_add(UC_HOOK_CODE, hook)
    for packet in packets if packets is not None else (None,):
        if packet is not None:
            input_length = len(packet)
            if not 0 < input_length <= MAX_ACCESS_UNIT:
                raise ValueError('Unexpected DMB access unit length')
            cpu.mem_write(input_address, packet)
            put(FRAME - 0xF0, input_length)
        for reg, value in ((UC_ARM_REG_R5, SCRATCH + 0x10), (UC_ARM_REG_R7, SURFACE_DESC),
                           (UC_ARM_REG_FP, FRAME), (UC_ARM_REG_SP, FRAME - 0x200)):
            cpu.reg_write(reg, value)
        trace.clear()
        cpu.emu_start(0x5B8B8, 0, count=1000)
        assert trace == expected, trace
    return displayed if video is not None else trace


def bridge_timeout_case(pe):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    base = pe.OPTIONAL_HEADER.ImageBase
    cpu.mem_map(base, (pe.OPTIONAL_HEADER.SizeOfImage + 4095) & ~4095)
    cpu.mem_write(base, pe.get_memory_mapped_image())
    cpu.mem_map(SCRATCH, 0x6000)
    context, command, request, response, written = range(SCRATCH, SCRATCH + 0xA00, 0x200)
    gate = 0x1025A188
    trace = []

    def put(address, *words):
        cpu.mem_write(address, struct.pack(f'<{len(words)}I', *words))

    def word(address):
        return struct.unpack('<I', cpu.mem_read(address, 4))[0]

    put(request, command, 2)
    put(response, SCRATCH + 0x1000, 64)
    put(0x1025A2E0, 11)
    put(context + 0x544, 22)
    put(gate, 0)

    def hook(machine, address, size, _):
        result = 0
        if address == 0x102562D8:
            trace.append('submit')
            result = 1
        elif address == 0x10258BF0:
            count, handles, all_events, timeout = (machine.reg_read(reg) for reg in (
                UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
            ))
            assert (count, all_events, timeout) == (2, 0, 10000)
            assert [word(handles), word(handles + 4)] == [11, 22]
            trace.append('wait_timeout')
            result = 0x102
        elif address == 0x1025639C:
            raise AssertionError('Parsed a reply despite timeout')
        elif address not in (0x10258AA0, 0x10258A90, 0x10258A70, 0x10258B40):
            return
        machine.reg_write(UC_ARM_REG_R0, result)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    timeout_hook = cpu.hook_add(UC_HOOK_CODE, hook)
    for opcode, expected in ((0x0803, ['submit', 'wait_timeout']),
                             (0x0803, []),
                             (0x0A00, ['submit', 'wait_timeout'])):
        trace.clear()
        put(command, opcode)
        put(written, 0xFFFFFFFF)
        for reg, value in ((UC_ARM_REG_R0, context), (UC_ARM_REG_R1, request),
                           (UC_ARM_REG_R2, response), (UC_ARM_REG_R3, written),
                           (UC_ARM_REG_SP, FRAME), (UC_ARM_REG_LR, FRAME + 0x100)):
            cpu.reg_write(reg, value)
        cpu.emu_start(0x1025590C, FRAME + 0x100, count=500)
        assert (cpu.reg_read(UC_ARM_REG_PC), cpu.reg_read(UC_ARM_REG_R0)) == (FRAME + 0x100, 0)
        assert (word(gate), word(context + 0x548), word(written)) == (1, 0, 0)
        assert trace == expected, (opcode, trace)
    cpu.hook_del(timeout_hook)
    return {
        'timeout': ['decode_wait_timeout', 'next_decode_blocked', 'version_query_reaches_transport'],
        'reload': [bridge_reload_case(cpu, result) for result in (0, 2)],
        'reset_arm_mmio': bridge_reset_case(cpu),
    }


def bridge_reload_case(cpu, successful_attempt):
    steps = {
        0x1025784C: 'reset', 0x10257530: 'load', 0x10257200: 'mmu',
        0x10256E68: 'configure', 0x102575E8: 'boot_handshake',
    }
    trace = []

    def hook(machine, address, size, _):
        result = 0
        if address in steps:
            trace.append(steps[address])
            if address == 0x102575E8:
                result = int(trace.count('boot_handshake') == successful_attempt)
        elif address != 0x10258B40:
            return
        machine.reg_write(UC_ARM_REG_R0, result)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    cpu.reg_write(UC_ARM_REG_R0, 0x10254410)
    cpu.reg_write(UC_ARM_REG_SP, FRAME)
    cpu.reg_write(UC_ARM_REG_LR, FRAME + 0x100)
    handle = cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(0x102578F4, FRAME + 0x100, count=500)
    cpu.hook_del(handle)
    result = cpu.reg_read(UC_ARM_REG_R0)
    assert cpu.reg_read(UC_ARM_REG_PC) == FRAME + 0x100
    assert result == int(successful_attempt != 0)
    assert trace == list(steps.values()) * (successful_attempt or 3), trace
    return {'simulated_success_on': successful_attempt or None,
            'attempts': trace.count('boot_handshake'), 'result': result}


def bridge_reset_case(cpu):
    prm, cm, shared = 0x48306000, 0x48004000, SCRATCH + 0x2000
    cpu.mem_map(prm, 0x1000)
    cpu.mem_map(cm, 0x1000)

    def put(address, value):
        cpu.mem_write(address, struct.pack('<I', value))

    put(0x1025A174, prm)
    put(0x1025A170, cm)
    put(0x1025A2F8, shared)
    put(prm + 0x34, 3)
    writes, events = [], []

    def record_write(machine, access, address, size, value, _):
        writes.append([f'{address:#010x}', value])

    def hook(machine, address, size, _):
        if address == 0x10257698:
            events.append('reset_status_timed_out')
        elif address == 0x102576C4:
            # Respond to the stock boot request without setting PRM status.
            assert bytes(machine.mem_read(shared + 0x800, 4)) == struct.pack('<I', 0xABCD5678)
            put(shared + 0x804, 0x5A5A7C7C)
            events.append('simulated_boot_reply')
        elif address in (0x10258A50, 0x10258B40):
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    def run(entry):
        cpu.reg_write(UC_ARM_REG_SP, FRAME)
        cpu.reg_write(UC_ARM_REG_LR, FRAME + 0x100)
        cpu.emu_start(entry, FRAME + 0x100, count=6000)
        assert cpu.reg_read(UC_ARM_REG_PC) == FRAME + 0x100

    for address in (prm, cm):
        cpu.hook_add(UC_HOOK_MEM_WRITE, record_write, begin=address, end=address + 0xFFF)
    cpu.hook_add(UC_HOOK_CODE, hook)
    run(0x1025784C)
    expected = [[f'{address:#010x}', value] for address, value in (
        (prm + 0x58, 0x700), (prm + 0x50, 4), (prm + 0x34, 0),
        (cm + 4, 1), (prm + 0x50, 7), (cm + 4, 7), (prm + 0x50, 5),
    )]
    assert writes == expected, writes
    put(prm + 0x58, 0)  # Hardware W1C effect and no reset-complete indication.
    run(0x102575E8)
    assert writes[len(expected):] == [[f'{prm + 0x50:#010x}', value] for value in (4, 4, 0)]
    assert events == ['reset_status_timed_out', 'simulated_boot_reply'], events
    assert cpu.reg_read(UC_ARM_REG_R0) == 1
    return {'register_writes': writes, 'boot_events': events, 'boot_result': 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--stock-disk', type=Path, required=True)
    parser.add_argument('--stock-bridge', type=Path, help='Optional extracted .061 dsp_bridge.dll')
    parser.add_argument('--stock-kernel-text', type=Path, help='Optional .061 kernel.dll RVA 0x1000 section')
    parser.add_argument('--dmb-video-ts', type=Path, help='Use the generated DMB countdown video in the ARM frame path')
    parser.add_argument('--dmb-host-backend', choices=('software', 'd3d11va', 'dxva2'), default='software')
    parser.add_argument('--output', type=Path, required=True, help='New build directory')
    args = parser.parse_args()
    with PyFatFS(str(args.stock_disk), offset=PARTITION_OFFSET, read_only=True) as fs:
        dmb = fs.readbytes('/Application/Tdmb/GDDTDMB.exe')
    if hashlib.sha256(dmb).hexdigest() != DMB_SHA256:
        parser.error('Expected GD13MY .061 stock GDDTDMB.exe')
    pe = pefile.PE(data=dmb)
    report = {'scope': 'Unicorn ARM with mocked OS, display calls, and registers',
              'dmb_cases': {f'{status:#010x}': frame_case(pe, status)
                            for status in (0, 0x80004001, E_FAIL)}}
    report['maf_stop'] = {
        f'reload_{reload}_display_{display}': maf_stop_case(pe, reload, display)
        for reload, display in ((0, 0), (1, 0), (0, 1), (1, 1))
    }
    if args.dmb_video_ts:
        import av
        from gd13my_countdown import DURATION, FPS, SIZE
        sys.path.insert(0, str(ROOT / 'src'))
        from gd13my_vid1 import HostVid1Decoder, Vid1Layout

        report['stock_dmb_transport'] = stock_transport_case(pe, args.dmb_video_ts.read_bytes(), SIZE)
        decoder = HostVid1Decoder(av, args.dmb_host_backend, Vid1Layout(*SIZE, 2 * SIZE[0]))
        try:
            with av.open(str(args.dmb_video_ts), format='mpegts') as transport:
                packets = (bytes(packet) for packet in transport.demux(video=0) if packet.size)
                frame_ids = frame_case(pe, 0, video=decoder, packets=packets)
            if frame_ids != list(range(DURATION * FPS)):
                raise ValueError('Stock DMB unlock path lost or reordered countdown frame IDs')
            report['dmb_host_video'] = {'backend': args.dmb_host_backend, 'unlocked_frames': len(frame_ids),
                                      'hardware_frames': decoder.hardware_frames,
                                      'decoded_pixels_bytes': decoder.pixel_bytes,
                                      'decode_seconds': round(decoder.decode_seconds, 6),
                                      'convert_and_copy_seconds': round(decoder.copy_seconds, 6)}
        finally:
            decoder.close()
    if args.stock_kernel_text:
        section = args.stock_kernel_text.read_bytes()
        if hashlib.sha256(section).hexdigest() != KERNEL_TEXT_SHA256:
            parser.error('Expected GD13MY .061 stock kernel.dll text section')
        report['kernel_dispatch'] = kernel_dispatch_case(section)
    if args.stock_bridge:
        bridge = args.stock_bridge.read_bytes()
        if hashlib.sha256(bridge).hexdigest() != BRIDGE_SHA256:
            parser.error('Expected GD13MY .061 stock dsp_bridge.dll')
        report['bridge_timeout'] = bridge_timeout_case(pefile.PE(data=bridge))
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / 'build') or output == ROOT / 'build':
        parser.error('--output must be below build/')
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=output) as work:
        target, _ = build(args.compiler.resolve(strict=True), Path(work), output, rom_exports(),
                          'i30-dsp-frame-lease-probe', EXIT_API,
                          tuple(EXPERIMENTS / name for name in (
                              'ce_dsp_frame_lease.c', 'ce_dsp_frame_lease_probe.c'
                          )), flags=('-Wall', '-Wextra', '-Werror'))
        report['lease_probe'] = AccelProbe(target).verify()
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
