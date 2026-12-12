"""Run the linked CE VID1 decoder and h264bsd fallback against an ARM API double."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import pack, unpack

import av
from unicorn.arm_const import UC_ARM_REG_SP

import emulate_ce_usb
from emulate_ce_usb import Machine, RAM
from gd13my_field_accel_log import summarize
from verify_h264_neon_chroma import video_sample


CLAIM, DEVICE, HEAP = 0x41, 0x42, 0x43
FIELD_FILE = 0x45
INPUT, OUTPUT, PACKET = 0x24000000, 0x24100000, 0x24200000
ALLOC, FREE, INIT, DECODE, CLEANUP = (0x220800, 0x220804, 0x220808, 0x22080c, 0x220810)


class Vid1(Machine):
    timeout_us = 20_000_000
    instruction_limit = 150_000_000

    def __init__(self, build, mode, width, height):
        binary = build / 'i30usb.dll'
        manifest = json.loads((build / 'abi.json').read_bytes())['i30usb.dll']
        assert sha256(binary.read_bytes()).hexdigest() == manifest['sha256']
        super().__init__(binary, base=0x30000000)
        self.functions = manifest['video_function_rvas']
        self.field_diag = RAM + 0x800 if manifest.get('field_accel_detail') and mode in (
            'normal', 'second-decode-fails', 'second-slot-change', 'second-foreign-table') else 0
        self.field_log = bytearray()
        self.field_ms = 0
        self.mode = mode
        self.width, self.height = width, height
        self.events = []
        self.error = 0
        self.decodes = 0
        self.open_attempts = 0
        self.buffers = []
        self.claim_open = self.device_open = False
        self.expected = b''
        self.software_frames = self.hardware_frames = 0
        self.heap_next = 0x21000000
        self.allocations = {}
        self.history_requests = []
        self.neon_queries = 0
        self.cpu.mem_map(self.heap_next, 32 * 1024 * 1024)
        self.cpu.mem_map(INPUT, 3 * 1024 * 1024)
        self.target = RAM + 0x500
        self.cpu.mem_write(self.target, pack('<5I', 1, self.hook('begin'), self.hook('end'),
                                             self.hook('planar'), self.hook('packed')))

    def call(self, symbol, *args):
        return self.run(self.functions[symbol], args)

    def open_decoder(self):
        if 'i30_video_open_selected' in self.functions:
            selection = {'software-selected': 'S', 'neon-unavailable': 'N'}.get(self.mode, 'X')
            decoder = self.call('i30_video_open_selected', ord(selection))
        else:
            decoder = self.call('i30_video_open')
        if self.field_diag:
            self.cpu.mem_write(self.field_diag, pack('<I', FIELD_FILE) + bytes(252))
            self.call('i30_video_measure', decoder, self.field_diag)
        return decoder

    def send(self, video, data, expected=None):
        self.expected = expected if expected is not None else data
        self.cpu.mem_write(PACKET, data)
        return self.call('i30_video_push', video, self.target, PACKET, len(data))

    def HeapAlloc(self, heap, flags, size, *_):
        assert heap == HEAP and not flags and size <= 4 * 1024 * 1024
        if self.mode == 'present-alloc-fails' and self.decodes == 2 and size == self.width * self.height * 3 // 2:
            self.mode = 'after-present-alloc-fails'
            return 0
        if size in (65536, 131072, 262144, 2097152):
            self.history_requests.append(size)
            if self.mode == 'history-grow-fails' and size == 131072:
                return 0
        addr = self.heap_next
        self.heap_next += (size + 15) & ~15
        self.allocations[addr] = size
        return addr

    def HeapFree(self, heap, flags, addr, *_):
        assert heap == HEAP and not flags
        del self.allocations[addr]
        return 1

    def GetProcessHeap(self, *_):
        return HEAP

    def WriteFile(self, handle, source, length, written, overlapped, *_):
        assert handle == FIELD_FILE and not overlapped and length <= 2048
        self.field_log.extend(self.cpu.mem_read(source, length))
        self.put(written, length)
        return 1

    def GetIdleTime(self, *_):
        return self.field_ms // 2

    def GetTickCount(self, *_):
        return self.field_ms

    def GlobalMemoryStatus(self, destination, *_):
        self.put(destination + 8, 128 * 1024 * 1024)
        self.put(destination + 12, 64 * 1024 * 1024)
        return 0

    def GetFileAttributesW(self, path, *_):
        assert self.text(path) == r'\DiskA3\i30-aa-neon-bgra.opt'
        return 0xffffffff

    def IsProcessorFeaturePresent(self, feature, *_):
        assert feature == 0x8000001b
        self.neon_queries += 1
        return 0

    def SetLastError(self, value, *_):
        self.error = value
        return 0

    def GetLastError(self, *_):
        return self.error

    def OutputDebugStringW(self, ptr, *_):
        self.events.append(self.text(ptr).strip())
        return 0

    def CreateEventW(self, attrs, manual, initial, name, *_):
        assert (attrs, manual, initial) == (0, 1, 0)
        assert self.text(name) == 'i30.GD13MY.VID1.Experimental'
        self.error = 183 if self.claim_open else 0
        self.claim_open = True
        return 0x44 if self.error else CLAIM

    def CreateFileW(self, name, access, share, security, disposition, flags, template):
        assert self.text(name) == 'VID1:'
        self.open_attempts += 1
        assert (access, share, security, disposition, flags, template) == (0, 0, 0, 3, 0, 0)
        if self.mode == 'no-device':
            return -1
        assert not self.device_open
        self.device_open = True
        return DEVICE

    def CloseHandle(self, handle, *_):
        if handle == DEVICE:
            assert self.device_open
            if self.mode == 'device-close-fails':
                return 0
            self.device_open = False
        elif handle == CLAIM:
            assert self.claim_open
            if self.mode == 'claim-close-fails':
                return 0
            self.claim_open = False
        else:
            assert handle == 0x44 and self.claim_open
        return 1

    def DeviceIoControl(self, handle, command, request, size, output, out_size, actual):
        assert self.device_open and handle == DEVICE and out_size == 4 and not actual
        self.events.append(command)
        if command in (ALLOC, FREE):
            assert size == 12
            va, pa, length = unpack('<III', self.cpu.mem_read(request, size))
            if command == ALLOC:
                address = (INPUT, OUTPUT)[len(self.buffers)]
                assert not va and not pa
                assert length == (300 * 1024 if address == INPUT else self.width * self.height * 2)
                if self.mode == 'second-alloc-fails' and address == OUTPUT:
                    return 0
                self.buffers.append(address)
                self.put(request, address)
                self.put(request + 4, address + 0x1000)
                if ((self.mode == 'short-input' and address == INPUT) or
                        (self.mode == 'short-output' and address == OUTPUT)):
                    self.put(request + 8, length - 1)
            else:
                self.buffers.remove(va)
            return 1

        assert size == 556
        r = unpack('<139I', self.cpu.mem_read(request, size))
        assert r[2:4] == (self.width, self.height)
        assert r[5:8] == (self.width, self.height, self.width * 2)
        assert r[30:33] == (0x75720000, 0x15050000, 0x29020000)
        if command == INIT:
            assert r[0] == 6 and r[8:13] == (0, 0, 0, 0, 0)
            self.put(output, 0)
            self.put(request + 0x74, 17 if self.mode == 'bad-slot' else 3)
            if self.mode == 'init-foreign-table':
                self.put(request + 0x18c, 1)
        elif command == DECODE:
            assert r[0] == 6 and r[1] == 0xffffffff and r[29] == 3
            assert r[8:13] == (INPUT, 0, len(self.expected), OUTPUT, 0)
            assert bytes(self.cpu.mem_read(INPUT, r[10])) == self.expected
            self.decodes += 1
            if self.mode == 'second-decode-fails' and self.decodes == 2:
                return 0
            if self.mode == 'restart-idr-then-fail' and self.decodes == 4:
                return 0
            if self.decodes == 2 and self.mode == 'second-slot-change':
                self.put(request + 0x74, 4)
            if self.decodes == 2 and self.mode == 'second-foreign-table':
                self.put(request + 0x18c, 1)
            if self.mode == 'second-status-fails' and self.decodes == 2:
                self.put(output, 0x80004001)
                self.put(request + 4, 0x76d)
                return 1
            if self.mode == 'second-positive-status' and self.decodes == 2:
                self.put(output, 1)
                self.put(request + 4, 0x76e)
                return 1
            self.cpu.mem_write(OUTPUT, b'\x80\x51\x80\x52' * (self.width * self.height // 2))
            self.put(output, 0)
            self.put(request + 4, 0 if self.mode == 'zero-status' else 0x65)
        else:
            assert command == CLEANUP and r[29] == 3 and not r[0x18c // 4]
            if self.mode == 'cleanup-foreign-table':
                self.put(request + 0x18c, 1)
            if self.mode == 'cleanup-fails':
                return 0
        return 1

    def packed(self, context, geometry, data, *_):
        assert context == 1 and data == OUTPUT
        assert unpack('<6I', self.cpu.mem_read(geometry, 24)) == (
            self.width, self.height, 0, 0, self.width, self.height)
        assert bytes(self.cpu.mem_read(data, 4)) == b'\x80\x51\x80\x52'
        if self.mode != 'gdi-output' and not (self.mode == 'present-alloc-fails' and self.decodes == 2):
            self.hardware_frames += 1
            return 1
        return 0

    def begin(self, context, *_):
        assert context == 1
        return 2

    def end(self, context, dc, *_):
        assert (context, dc) == (1, 2)
        return 0

    def StretchDIBits(self, dc, *_):
        assert dc == 2
        pixels = self.word(self.cpu.reg_read(UC_ARM_REG_SP) + 20)
        assert pixels != OUTPUT and bytes(self.cpu.mem_read(pixels, 4)) == b'\x4c\x4c\x4c\xff'
        self.hardware_frames += 1
        return 1

    def planar(self, context, geometry, data, *_):
        assert context == 1 and data not in (INPUT, OUTPUT)
        assert unpack('<6I', self.cpu.mem_read(geometry, 24)) == (
            self.width, self.height, 0, 0, self.width, self.height)
        self.software_frames += 1
        return 1


def verify(build, mode, width, height):
    codec = av.CodecContext.create('h264', 'r')
    fixture = video_sample(width, height, 4, motion=True)
    packets = [bytes(packet) for packet in codec.parse(fixture) + codec.parse()]
    assert len(packets) == 4
    test = Vid1(build, mode, width, height)
    decoder = test.open_decoder()
    assert decoder
    if mode in ('split-headers', 'restart-idr-then-fail'):
        idr = re.search(rb'\x00\x00\x00?\x01[\x25\x45\x65]', packets[0])
        assert idr and idr.start() > 0
        offset = idr.start()
        if mode == 'split-headers':
            assert test.send(decoder, packets[0][:offset]) == 0
            assert test.send(decoder, packets[0][offset:], packets[0]) == 1
            packets = packets[1:3]
        else:
            packets = [packets[0], packets[1], packets[0][offset:], packets[1]]
    else:
        packets = packets[:3]
    if mode in ('large-history', 'history-grow-fails'):
        filler = b'\x00\x00\x01\x0c' + b'\xff' * 70000 + b'\x80'
        packets = [packet + filler if mode == 'large-history' or i == 1 else packet
                   for i, packet in enumerate(packets)]
    for packet in packets:
        assert test.send(decoder, packet) == 1
    test.call('i30_video_close', decoder)
    assert not test.allocations

    commands = [entry for entry in test.events if isinstance(entry, int)]
    release = [CLEANUP, FREE, FREE]
    normal = [ALLOC, ALLOC, INIT, DECODE, DECODE, DECODE] + release
    if mode in ('normal', 'zero-status', 'split-headers', 'gdi-output', 'device-close-fails', 'claim-close-fails'):
        assert commands == normal
        assert (test.hardware_frames, test.software_frames) == (3, 0)
    elif mode == 'large-history':
        assert commands == normal and (test.hardware_frames, test.software_frames) == (3, 0)
        assert test.history_requests == [131072, 262144]
    elif mode == 'history-grow-fails':
        assert commands == normal[:4] + release
        assert (test.hardware_frames, test.software_frames) == (1, 2)
        assert test.history_requests[:2] == [65536, 131072]
    elif mode == 'present-alloc-fails':
        assert commands == normal[:5] + release
        assert (test.hardware_frames, test.software_frames) == (1, 2)
    elif mode in ('no-device', 'software-selected', 'neon-unavailable'):
        assert not commands and (test.hardware_frames, test.software_frames) == (0, 3)
        assert test.neon_queries == int(mode == 'neon-unavailable')
    elif mode == 'second-alloc-fails':
        assert commands == [ALLOC, ALLOC, FREE] and test.software_frames == 3
    elif mode in ('short-input', 'short-output'):
        count = 1 if mode == 'short-input' else 2
        assert commands == [ALLOC] * count + [FREE] * count
        assert (test.hardware_frames, test.software_frames) == (0, 3)
    elif mode in ('bad-slot', 'init-foreign-table'):
        assert commands == normal[:3] and test.software_frames == 3
    elif mode in ('second-decode-fails', 'second-status-fails', 'second-slot-change',
                  'second-foreign-table', 'second-positive-status'):
        assert commands == normal[:5] and (test.hardware_frames, test.software_frames) == (1, 2)
    elif mode == 'restart-idr-then-fail':
        assert commands == normal[:6] + [DECODE] and (test.hardware_frames, test.software_frames) == (3, 1)
    elif mode in ('cleanup-fails', 'cleanup-foreign-table'):
        assert commands == normal[:7] and test.hardware_frames == 3

    retained_dma = mode in ('bad-slot', 'init-foreign-table', 'cleanup-foreign-table',
                            'second-decode-fails', 'second-status-fails', 'second-slot-change', 'second-foreign-table',
                            'restart-idr-then-fail', 'cleanup-fails', 'second-positive-status')
    retained_device = retained_dma or mode == 'device-close-fails'
    retained_claim = retained_device or mode == 'claim-close-fails'
    retained = retained_claim, retained_device, retained_dma
    assert (test.claim_open, test.device_open, bool(test.buffers)) == retained
    if test.field_diag:
        test.field_ms = 5000
        test.call('i30_field_sample', test.field_diag, len(packets), 1)
        telemetry = summarize(test.field_log)['accelerated_counts_and_local_delay']
        assert telemetry['vid_init_try_ok'] == [1, 1]
        if mode == 'normal':
            assert telemetry['vid_decode_try_ok'] == [3, 3]
            assert telemetry['vid_fail_sw_pictures'] == [0, 0]
            assert telemetry['vid_return_ok_unknown'] == [1, 0]
        else:
            assert telemetry['vid_decode_try_ok'] == [2, 1]
            assert telemetry['vid_fail_sw_pictures'] == [1, 2]
            assert telemetry['vid_return_ok_unknown'] == [0, 1]
    if retained_claim:
        retry = test.open_decoder()
        assert test.send(retry, packets[0]) == 1
        test.call('i30_video_close', retry)
        assert [entry for entry in test.events if isinstance(entry, int)] == commands
        assert (test.claim_open, test.device_open, bool(test.buffers)) == retained and not test.allocations
    detail = ', including field counters' if test.field_diag else ''
    print(f'{width}x{height} {mode}: {len(commands)} VID1 calls, frame and ownership checks passed{detail}')


def verify_admission(build):
    fixture = video_sample(320, 240, 1, motion=True)
    units = re.split(rb'\x00\x00\x00?\x01', fixture)
    sps = next(unit for unit in units if unit and unit[0] & 31 == 7)
    pps = next(unit for unit in units if unit and unit[0] & 31 == 8)
    idr = next(unit for unit in units if unit and unit[0] & 31 == 5)

    def slice_nal(kind, first_mb, mode, pps_id, frame=0):
        def ue(value):
            binary = f'{value + 1:b}'
            return '0' * (len(binary) - 1) + binary

        bits = ue(first_mb) + ue(mode) + ue(pps_id) + f'{frame:04b}' + '1'  # RBSP trailing bit
        bits += '0' * (-len(bits) % 8)
        return bytes((0x60 | kind,)) + int(bits, 2).to_bytes(len(bits) // 8, 'big')

    for label, entries in (
            ('truncated PPS', (sps, b'\x68\xc8', idr)),
            ('IDR with nonzero frame_num', (sps, pps, slice_nal(5, 0, 2, 0, 1))),
            ('foreign SPS', (sps, b'\x68\xa2', idr)),
            ('foreign PPS', (sps, pps, slice_nal(1, 0, 0, 1))),
            ('B slice', (sps, pps, slice_nal(1, 0, 1, 0))),
            ('mixed pictures', (sps, pps, idr, slice_nal(1, 1, 0, 0, 1)))):
        test = Vid1(build, 'normal', 320, 240)
        decoder = test.open_decoder()
        assert decoder
        test.send(decoder, b''.join(b'\x00\x00\x01' + entry for entry in entries))
        test.call('i30_video_close', decoder)
        assert not test.open_attempts and not any(isinstance(event, int) for event in test.events), label
        assert not test.claim_open and not test.device_open and not test.decodes and not test.allocations, label
        assert any('switching to h264bsd' in line for line in test.events if isinstance(line, str)), label
    print('6 unsupported H.264 header/access-unit cases reached software without opening VID1')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('--rom-exports', type=Path, default=emulate_ce_usb.FORMAT)
    args = parser.parse_args()
    emulate_ce_usb.FORMAT = args.rom_exports.resolve(strict=True)
    for dims in ((320, 240), (480, 272), (640, 352), (800, 480)):
        verify(args.build, 'normal', *dims)
    for case in ('zero-status', 'second-positive-status', 'split-headers', 'gdi-output', 'present-alloc-fails', 'no-device',
                 'second-alloc-fails', 'short-input', 'short-output', 'bad-slot',
                 'second-decode-fails', 'second-status-fails', 'second-slot-change', 'second-foreign-table',
                 'init-foreign-table', 'cleanup-foreign-table', 'restart-idr-then-fail', 'cleanup-fails',
                 'device-close-fails', 'claim-close-fails', 'large-history', 'history-grow-fails'):
        verify(args.build, case, 320, 240)
    runtime = json.loads((args.build / 'abi.json').read_bytes())['i30usb.dll']['video_function_rvas']
    if 'i30_video_open_selected' in runtime:
        for case in ('software-selected', 'neon-unavailable'):
            verify(args.build, case, 320, 240)
        verify_admission(args.build)
