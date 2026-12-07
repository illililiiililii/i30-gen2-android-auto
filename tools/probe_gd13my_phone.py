"""Run the GD13MY ARM USB client against a selected physical USB port at the CE API boundary."""

import argparse
import json
from pathlib import Path
import struct
import sys
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from emulate_ce_usb import USB_ENDPOINT_RECORD_BYTES, USB_ENDPOINT_TABLE_STRIDE, UsbClient
from gd13my_usb_pc import AUTO_PHONE_IDS
from i30_receiver.cli import libusb_path
from i30_receiver.transport import (GD13MY_ACCESSORY_IDENTITY, Disconnected, InterfaceNotReady,
                                    Timeout, TransportError, request_aoa)
from i30_receiver.usb_pc import PyUsb

DEFAULT_DLL = Path(__file__).resolve().parents[1] / 'build/ce-aa-usb-v6/i30usb.dll'


def identity(device):
    return device.vendor, device.product


class LiveUsbClient(UsbClient):
    timeout_us = 5_000_000

    def __init__(self, dll, backend, device, configuration, link=None):
        super().__init__(dll, 'version' if link else 'switch')
        self.backend, self.phone, self.link = backend, device, link
        self.transfer_error = None
        self.wire_reads = []
        self.started = monotonic()
        raw = backend.get_device(device)
        desc = bytearray(18)
        desc[:2] = bytes((18, 1))
        desc[4] = raw.bDeviceClass
        struct.pack_into('<HH', desc, 8, device.vendor, device.product)
        interfaces = list(configuration)
        if not 1 <= len(interfaces) <= 32:
            raise TransportError('The active USB configuration exceeds the .061 interface limit')
        selected = 0
        endpoint_sets = [
            [struct.pack('<BBBBHB', 7, 5, endpoint.bEndpointAddress, endpoint.bmAttributes,
                         endpoint.wMaxPacketSize, endpoint.bInterval) for endpoint in interface]
            for interface in interfaces
        ]
        if any(len(endpoints) != interface.bNumEndpoints
               or len(endpoints) * USB_ENDPOINT_RECORD_BYTES > USB_ENDPOINT_TABLE_STRIDE
               for interface, endpoints in zip(interfaces, endpoint_sets)):
            raise TransportError('The active USB configuration has an invalid endpoint inventory')
        if link is not None:
            selected = next((i for i, item in enumerate(interfaces)
                             if (item.bInterfaceNumber, item.bAlternateSetting, item.bInterfaceClass,
                                 item.bInterfaceSubClass, item.bInterfaceProtocol)
                             == (link.interface_number, 0, link.interface_class,
                                 link.interface_subclass, link.interface_protocol)), None)
            if selected is None:
                raise TransportError('The opened accessory interface is missing from the descriptor inventory')
            if len(endpoint_sets[selected]) != 2:
                raise TransportError('The .061 USB client requires two accessory endpoints')
        records = [bytes((9, 4, item.bInterfaceNumber, item.bAlternateSetting, item.bNumEndpoints,
                          item.bInterfaceClass, item.bInterfaceSubClass, item.bInterfaceProtocol, 0))
                   for item in interfaces]
        self.load_descriptors(desc, records, selected, endpoint_sets)

    def GetTickCount(self, *_):
        return int((monotonic() - self.started) * 1000)

    def io_timeout(self, limit):
        remaining = 3000 - self.GetTickCount()
        if remaining <= 0:
            raise Timeout('The .061 driver USB deadline elapsed')
        return min(limit, remaining)

    def vendor(self, device, callback, context, flags, setup, buffer, physical):
        request_type, code, value, index, size = struct.unpack('<BBHHH', self.cpu.mem_read(setup, 8))
        if self.link is not None or device != 123 or any((callback, context, physical, value)):
            raise ValueError('Unexpected ARM vendor transfer arguments')
        self.vendor_calls.append(code)
        try:
            timeout = self.io_timeout(1000)
            if (request_type, code, index, size, flags) == (0xc0, 51, 0, 2, 0x180):
                data = self.backend.control_in(self.phone, code, size, timeout)
                if len(data) > size:
                    raise TransportError('AOA protocol response exceeded the buffer')
                self.cpu.mem_write(buffer, data)
                return self.issue(len(data))
            if request_type == 0x40 and flags == 0x100:
                if code == 52 and 0 <= index < 4 and 0 < size <= 255:
                    data = bytes(self.cpu.mem_read(buffer, size))
                    self.backend.control_out(self.phone, code, index, data, timeout)
                    return self.issue(size)
                if (code, index, size, buffer) == (53, 0, 0, 0):
                    try:
                        self.backend.control_out(self.phone, code, index, b'', timeout)
                    except Disconnected:
                        pass
                    return self.issue(0)
            raise ValueError('Unexpected ARM AOA request')
        except TransportError as error:
            self.transfer_error = f'AOA request {code}: {error}'
            return 0

    def bulk(self, pipe, callback, context, flags, size, buffer, physical):
        if self.link is None or any((callback, context, physical)) or not 0 < size <= 16:
            raise ValueError('Unexpected ARM bulk transfer arguments')
        try:
            timeout = self.io_timeout(3000)
            if (pipe, flags) == (self.link.input_endpoint, 0x180):
                data = self.link.read(timeout, size=size)
                if len(data) > size:
                    raise TransportError('Bulk input exceeded the ARM buffer')
                self.wire_reads.append(data.hex())
                self.cpu.mem_write(buffer, data)
                return self.issue(len(data))
            if (pipe, flags) == (self.link.output_endpoint, 0x100):
                data = bytes(self.cpu.mem_read(buffer, size))
                self.link.write(data, timeout)
                self.wire_writes.append(data.hex())
                return self.issue(size)
            raise ValueError('Unexpected ARM accessory endpoint')
        except TransportError as error:
            self.transfer_error = f'Bulk endpoint {pipe:#x}: {error}'
            return 0


def attach(backend, device, dll, log):
    raw = backend.get_device(device)
    if device.accessory:
        try:
            # Save the descriptors before the direct WinUSB open releases libusb.
            config = list(backend.active_configuration(raw))
        except TransportError:
            backend.dispose(raw)
            raise
        link = backend.open_accessory(device, raw=raw, release_libusb=True)
    else:
        raw = backend.control(device)
        link = None
    try:
        if link is None:
            config = list(backend.active_configuration(raw))
        client = LiveUsbClient(dll, backend, device, config, link)
        result = client.attach()
        log('arm_usb_attach', **result, version_response_packets=client.wire_reads,
            transfer_error=client.transfer_error)
        if client.transfer_error:
            raise TransportError(client.transfer_error)
        return result
    finally:
        if link is not None:
            link.close()
        else:
            backend.release_control(device)


def run_probe(backend, port, dll, log):
    def on_port():
        matches = [item for item in backend.devices() if item.port == port]
        if len(matches) > 1:
            raise TransportError('Physical USB port is ambiguous')
        return matches[0] if matches else None

    device = on_port()
    if device is None:
        raise TransportError('No device on the selected physical USB port')
    if device.mass_storage:
        raise TransportError('Selected device is USB mass storage')
    log('windows_usb_enumerated', port=port, vid=f'{device.vendor:04x}', pid=f'{device.product:04x}')
    log('opening_windows_usb')
    switching = not device.accessory
    initial_identity = identity(device)
    if switching and initial_identity not in AUTO_PHONE_IDS:
        protocol = request_aoa(backend, device, GD13MY_ACCESSORY_IDENTITY)
        log('host_aoa_switch', protocol=protocol)
    elif switching:
        result = attach(backend, device, dll, log)
        if 'Switch' not in result['signals'] or not result['accepted']:
            raise TransportError('The ARM driver did not start the AOA switch')

    deadline = monotonic() + 8
    last_error = None
    while monotonic() < deadline:
        device = on_port()
        if device is not None and device.accessory and not device.mass_storage:
            if switching and last_error is None:
                log('aoa_reenumerated', port=port, pid=f'{device.product:04x}')
            try:
                result = attach(backend, device, dll, log)
            except (Disconnected, InterfaceNotReady) as exc:
                last_error = exc
            else:
                break
        elif device is not None and not (switching and identity(device) == initial_identity and not device.mass_storage):
            raise TransportError('A different USB device appeared on the selected port')
        sleep(0.1)
    else:
        if last_error is not None:
            raise Timeout(f'Accessory data interface did not become ready: {last_error}') from last_error
        raise Timeout('The phone did not present an AOA accessory interface')
    if not result['accepted'] or 'Ready' not in result['signals']:
        raise TransportError('The ARM driver did not receive a valid plain Android Auto version response')
    log('arm_aa_version_verified', projection=False)


def inspect_port(backend, port, log):
    matches = [row for row in backend.devices() if row.port == port]
    if len(matches) != 1:
        raise TransportError('USB port is empty or ambiguous')
    row = matches[0]
    raw = backend.get_device(row)
    log('windows_usb_enumerated', port=port, vid=f'{row.vendor:04x}', pid=f'{row.product:04x}',
        accessory=row.accessory, speed=raw.speed)
    try:
        for index in range(raw.bNumConfigurations):
            config = backend.invoke(lambda: raw[index])
            for interface in config:
                log('cached_usb_interface', configuration=config.bConfigurationValue,
                    number=interface.bInterfaceNumber, alternate=interface.bAlternateSetting,
                    usb_class=f'{interface.bInterfaceClass:02x}',
                    subclass=f'{interface.bInterfaceSubClass:02x}', protocol=f'{interface.bInterfaceProtocol:02x}',
                    endpoints=[f'{endpoint.bEndpointAddress:02x}' for endpoint in interface])
        active = backend.active_configuration(raw)
        log('windows_usb_opened', active_configuration=active.bConfigurationValue)
    except TransportError as exc:
        log('windows_usb_open_failed', message=str(exc))
        raise
    finally:
        backend.dispose(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--list', action='store_true', help='List USB IDs and ports without opening them')
    modes.add_argument('--inspect', metavar='BUS-PORT', help='Inspect cached descriptors and try opening the USB port')
    modes.add_argument('--device', metavar='BUS-PORT', help='Run AOA and the version exchange on this port')
    parser.add_argument('--libusb', type=Path, default=libusb_path())
    parser.add_argument('--dll', type=Path, default=DEFAULT_DLL)
    args = parser.parse_args()

    def log(event, **fields):
        print(json.dumps({'event': event, **fields}), flush=True)

    try:
        backend = PyUsb(args.libusb)
        if args.list:
            for row in backend.devices():
                if row.port:
                    log('windows_usb_enumerated', port=row.port, vid=f'{row.vendor:04x}', pid=f'{row.product:04x}',
                        accessory=row.accessory, device_mass_storage=row.mass_storage)
        elif args.inspect:
            inspect_port(backend, args.inspect, log)
        else:
            if not args.dll.is_file():
                raise ValueError(f'Build the ARM CE client first: {args.dll}')
            run_probe(backend, args.device, args.dll, log)
        return 0
    except (TransportError, ValueError, OSError, RuntimeError) as error:
        log('probe_failed', message=str(error), projection=False)
        return 1


if __name__ == '__main__':
    sys.exit(main())
