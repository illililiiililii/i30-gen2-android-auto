"""Read-only, single-LUN USB bulk storage for the WinCE MUSB emulator."""

from collections import Counter, deque
from os import fstat
import struct

from gd13my_musb import HostMusb, UsbTransferError, UsbTransferPending


class ReadOnlyUsbStorage:
    control_packet_size = 64
    device_descriptor = bytes.fromhex('120100020000004009120100000100000001')

    def __init__(self, image, *, high_speed=True):
        self.image = image
        size = fstat(image.fileno()).st_size
        if not size or size % 512 or size // 512 >= 2**32:
            raise ValueError('USB media must contain 1 to 2**32-1 512-byte blocks')
        self.blocks = size // 512
        self.configuration = 0
        self.packet_size = 512 if high_speed else 64
        self.high_speed = high_speed
        self.controller = HostMusb(self, trace_dma=True)
        self.sense = (0, 0)
        self.commands, self.controls = Counter(), Counter()
        self.reads = deque(maxlen=32)
        self.incoming = deque()
        self.transfers = deque(maxlen=32)
        self.block_transfers = deque(maxlen=128)

    def reset(self):
        self.configuration = 0
        self.incoming.clear()
        self.sense = (0, 0)

    def attach_on_stock_startup(self, cpu):
        from unicorn import UC_HOOK_CODE

        from gd13my_arm import translate

        def attach(machine, address, _size, _data):
            mapping = translate(machine, address)
            if mapping and mapping.physical == 0x80D48160:
                self.controller.set_cable(True, high_speed=self.high_speed)

        cpu.hook_add(UC_HOOK_CODE, attach, begin=0x12160, end=0x12160)

    def report(self):
        return {'connected': self.controller.connected, 'configuration': self.configuration,
                'controls': dict(self.controls), 'scsi': dict(self.commands), 'recent_reads': list(self.reads),
                'recent_transfers': list(self.transfers), 'recent_block_transfers': list(self.block_transfers),
                'pending_in': sorted(self.controller.pending_reads),
                'bulk_dma': dict(self.controller.trace_dma)}

    def control(self, setup, _payload):
        kind, request, value, index, length = setup
        self.controls[f'{kind:02x}/{request:02x}/{value:04x}'] += 1
        if (kind, request) == (0x80, 6):
            tag = value >> 8
            if tag == 1:
                return self.device_descriptor[:length]
            if tag in (2, 7):
                size = self.packet_size if tag == 2 else 64 if self.high_speed else 512
                descriptor = bytearray.fromhex('0902200001010080320904000002080650000705810200020007050102000200')
                descriptor[1] = tag
                for offset in (22, 29):
                    struct.pack_into('<H', descriptor, offset, size)
                return descriptor[:length]
            if tag == 6:
                return bytes.fromhex('0a060002000000400100')[:length]
        if (kind, request) == (0x80, 8):
            return bytes([self.configuration])[:length]
        if (kind, request) == (0, 9) and value in (0, 1):
            self.configuration = value
            self.incoming.clear()
            return b''
        if (kind, request) == (0xA1, 0xFE) and index == 0:
            return b'\0'[:length]
        if (kind, request) == (0x21, 0xFF) and index == 0:
            self.incoming.clear()
            self.sense = (0, 0)
            return b''
        if (kind, request) in ((0, 5), (2, 1)):
            return b''
        if request == 0 and kind in (0x80, 0x81, 0x82):
            return bytes(min(length, 2))
        raise UsbTransferError('Unsupported storage USB request')

    def command(self, cdb, size):
        opcode = cdb[0]
        self.commands[f'{opcode:02x}'] += 1
        if opcode in (0x00, 0x1B, 0x1E, 0x35):
            return b''
        if opcode == 0x12 and not cdb[1] & 1:
            return (bytes.fromhex('008005021f000000') + b'I30EMU  ' + b'USB Update Disk ' + b'1.00')[:cdb[4]]
        if opcode == 0x03:
            key, code = self.sense
            self.sense = (0, 0)
            return bytes((0x70, 0, key, 0, 0, 0, 0, 10, 0, 0, 0, 0, code, 0, 0, 0, 0, 0))[:cdb[4]]
        if opcode == 0x25:
            return struct.pack('>II', self.blocks - 1, 512)
        if opcode == 0x23:
            return struct.pack('>IIBBH', 8, self.blocks, 2, 0, 512)
        if opcode == 0x1A:
            return b'\x03\x00\x80\x00'[:cdb[4]]
        if opcode == 0x5A:
            return b'\x00\x06\x00\x80\x00\x00\x00\x00'[:int.from_bytes(cdb[7:9], 'big')]
        if opcode in (0x28, 0xA8):
            lba = int.from_bytes(cdb[2:6], 'big')
            count = int.from_bytes(cdb[7:9] if opcode == 0x28 else cdb[6:10], 'big')
            if lba + count > self.blocks or count * 512 != size:
                self.sense = (5, 0x21)
                return None
            self.image.seek(lba * 512)
            data = self.image.read(size)
            if len(data) == size:
                self.reads.append((lba, count))
                return data
            self.sense = (3, 0x11)
            return None
        self.sense = (7, 0x27) if opcode in (0x0A, 0x2A, 0xAA) else (5, 0x20)
        return None

    def write(self, endpoint, data):
        if endpoint != 1 or len(data) != 31 or self.incoming:
            raise UsbTransferError('Unexpected storage bulk OUT packet')
        signature, tag, size, direction, lun, length = struct.unpack_from('<4sIIBBB', data)
        if signature != b'USBC' or lun or direction not in (0, 0x80) or not 1 <= length <= 16:
            raise UsbTransferError('Invalid single-LUN command wrapper')
        cdb = data[15:]
        if size and not direction:
            self.commands[f'{cdb[0]:02x}'] += 1
            self.sense = (7, 0x27)
            raise UsbTransferError('Update media is read-only')
        payload = self.command(cdb, size)
        transferred = (payload or b'')[:size]
        self.transfers.append({'tag': tag, 'opcode': f'{cdb[0]:02x}', 'requested_bytes': size,
                               'data_sent': 0, 'status_sent': 0})
        if cdb[0] in (0x28, 0xA8):
            transfer = self.transfers[-1]
            transfer['lba'] = int.from_bytes(cdb[2:6], 'big')
            self.block_transfers.append(transfer)
        if size and (transferred or payload is None):
            self.incoming.append(transferred)
        self.incoming.append(struct.pack('<4sIIB', b'USBS', tag, size - len(transferred), int(payload is None)))

    def read(self, endpoint, size):
        if endpoint != 0x81:
            raise UsbTransferError('Unknown storage bulk IN endpoint')
        if not self.incoming:
            raise UsbTransferPending()
        status = len(self.incoming) == 1
        stage = self.incoming.popleft()
        if len(stage) > size:
            self.incoming.appendleft(stage[size:])
        packet = stage[:size]
        self.transfers[-1]['status_sent' if status else 'data_sent'] += len(packet)
        return packet
