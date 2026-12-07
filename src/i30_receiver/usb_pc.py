"""PyUSB/libusb adapter for the PC. USB driver selection stays with the OS."""

import sys
from pathlib import Path

from .transport import Device, Disconnected, InterfaceNotReady, READ_SIZE, Timeout, TransportError


def _usb_error_detail(exc):
    """Keep libusb/OS codes that PyUSB otherwise flattens into a message."""
    backend = getattr(exc, "backend_error_code", None)
    errno_value = getattr(exc, "errno", None)
    native = getattr(exc, "win_error", None)
    if native is None:
        native = getattr(exc, "os_error", None)
    return (f" [libusb={backend if backend is not None else 'unknown'}"
            f" errno={errno_value if errno_value is not None else 'unknown'}"
            f" native={native if native is not None else 'unavailable'}]")


def _is_adb_interface(interface):
    """AOA+ADB exposes ADB on a separate, higher-numbered vendor interface."""
    return (interface.bInterfaceNumber != 0 and
            interface.bInterfaceClass == 0xff and
            interface.bInterfaceSubClass == 0x42)


def _has_adb_interface(configuration):
    """Detect the extra WinUSB interface that makes libusb index both as 0."""
    return any(_is_adb_interface(interface) for interface in configuration)


def _accessory_interface(configuration):
    """Pick the lowest alt-0 vendor interface with one bulk IN and one bulk OUT."""
    candidates = []
    for interface in configuration:
        if (interface.bAlternateSetting != 0 or interface.bInterfaceClass != 0xff or
                interface.bInterfaceSubClass == 0x42):
            continue
        bulk_in = [endpoint for endpoint in interface
                   if (endpoint.bmAttributes & 3) == 2 and (endpoint.bEndpointAddress & 0x80)]
        bulk_out = [endpoint for endpoint in interface
                    if (endpoint.bmAttributes & 3) == 2 and not (endpoint.bEndpointAddress & 0x80)]
        if len(bulk_in) != 1 or len(bulk_out) != 1:
            continue
        if not (bulk_in[0].bEndpointAddress & 0x7f) or not getattr(bulk_in[0], "wMaxPacketSize", 0):
            continue
        if not (bulk_out[0].bEndpointAddress & 0x7f) or not getattr(bulk_out[0], "wMaxPacketSize", 0):
            continue
        candidates.append((interface.bInterfaceNumber, interface,
                           bulk_in[0].bEndpointAddress, bulk_out[0].bEndpointAddress))
    if not candidates:
        raise TransportError("Accessory data interface has missing or malformed bulk endpoints")
    candidates.sort(key=lambda candidate: candidate[0])
    return candidates[0][1], candidates[0][2], candidates[0][3]


class PyUsb:
    def __init__(self, library: Path | None = None, bulk_handle_factory=None):
        import usb.backend.libusb1
        import usb.core
        import usb.util

        self.core = usb.core
        self.util = usb.util
        kwargs = {} if library is None else {"find_library": lambda _: str(library.resolve())}
        self.backend = usb.backend.libusb1.get_backend(**kwargs)
        if self.backend is None:
            raise TransportError("libusb is unavailable; install it or pass --libusb")
        self.inventory = {}
        self.control_handles = {}
        self.bulk_handle_factory = bulk_handle_factory

    def invoke(self, function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except self.core.USBTimeoutError as exc:
            raise Timeout("USB I/O timed out") from exc
        except self.core.USBError as exc:
            if exc.backend_error_code == -4:
                raise Disconnected("USB device removed") from exc
            raise TransportError(f"USB I/O failed: {exc}{_usb_error_detail(exc)}") from exc

    def devices(self):
        found = self.invoke(lambda: list(self.core.find(find_all=True, backend=self.backend)))
        rows = {}
        for raw in found:
            ports = raw.port_numbers
            port = f"{raw.bus}-" + ".".join(map(str, ports)) if raw.bus is not None and ports else None
            row = Device(port, raw.idVendor, raw.idProduct, raw.address, raw.bDeviceClass == 8)
            rows[row] = raw
        self.inventory = rows
        return sorted(rows, key=lambda row: (row.port or "", row.address or 0, row.vendor, row.product))

    def control(self, device):
        if device in self.control_handles:
            return self.control_handles[device]
        raw = self.get_device(device)
        # Many USB sticks identify as per-interface rather than device class 8.
        try:
            configuration = self.active_configuration(raw)
            if raw.bDeviceClass == 9 or any(i.bInterfaceClass in (8, 9) for i in configuration):
                raise TransportError("Selected configuration contains USB storage or a hub")
        except TransportError:
            self.dispose(raw)
            raise
        self.control_handles[device] = raw
        return raw

    def get_device(self, device):
        try:
            return self.inventory[device]
        except KeyError as exc:
            raise Disconnected("Selected USB device disappeared") from exc

    def control_in(self, device, request, length, timeout_ms):
        raw = self.control(device)
        return bytes(self.invoke(raw.ctrl_transfer, 0xc0, request, 0, 0, length, timeout=timeout_ms))

    def control_out(self, device, request, index, payload, timeout_ms):
        raw = self.control(device)
        written = self.invoke(raw.ctrl_transfer, 0x40, request, 0, index, payload, timeout=timeout_ms)
        if written != len(payload):
            raise TransportError("Short AOA control write")

    def release_control(self, device):
        raw = self.control_handles.pop(device, None)
        if raw is not None:
            self.dispose(raw)

    def dispose(self, raw):
        try:
            self.util.dispose_resources(raw)
        except self.core.USBError:
            pass  # An already unplugged device has no active handle to return.

    def active_configuration(self, raw):
        try:
            return self.invoke(raw.get_active_configuration)
        except NotImplementedError as exc:
            # PyUSB maps libusb's NOT_SUPPORTED to this exception. On Windows
            # the device can enumerate before its interface driver is ready.
            raise InterfaceNotReady("USB interface driver is not ready or unsupported") from exc

    def open_accessory(self, device, *, raw=None, release_libusb=False):
        if not device.accessory:
            raise TransportError("Device has no AOA accessory data interface")
        if raw is None:
            raw = self.get_device(device)
        try:
            config = self.active_configuration(raw)
            if any(item.bInterfaceClass == 8 for item in config):
                raise TransportError("USB mass storage interface is present")
            interface, input_endpoint, output_endpoint = _accessory_interface(config)
            if sys.platform == 'win32' and _has_adb_interface(config):
                # libusb can index both custom WinUSB interfaces as 0. Open the
                # selected AOA path itself rather than retrying on ADB's pipes.
                from .usb_winusb import open_aoa_bulk_handle
                if any(
                    other != device and (other.vendor, other.product) == (device.vendor, device.product)
                    for other in self.inventory
                ):
                    raise InterfaceNotReady("Multiple accessories share this VID/PID on Windows")
                factory = self.bulk_handle_factory or open_aoa_bulk_handle
                if release_libusb:
                    # This host denies a second WinUSB handle while libusb owns
                    # the AOA interface. The direct handle carries bulk and
                    # control transfers after the switch, so release libusb here.
                    self.dispose(raw)
                bulk_handle = factory(
                    vendor=device.vendor, product=device.product,
                    address=getattr(raw, 'address', None),
                    interface_number=interface.bInterfaceNumber,
                    input_endpoint=input_endpoint, output_endpoint=output_endpoint)
                return UsbLink(self, bulk_handle, input_endpoint, output_endpoint,
                               interface_number=interface.bInterfaceNumber,
                               interface_class=interface.bInterfaceClass,
                               interface_subclass=interface.bInterfaceSubClass,
                               interface_protocol=interface.bInterfaceProtocol,
                               configuration=config.bConfigurationValue,
                               transport='winusb-direct')
            try:
                self.invoke(self.util.claim_interface, raw, interface.bInterfaceNumber)
            except NotImplementedError as exc:
                raise InterfaceNotReady("USB accessory interface driver is not ready or unsupported") from exc
        except (TransportError, ValueError):
            self.dispose(raw)
            raise
        return UsbLink(self, raw, input_endpoint, output_endpoint,
                       interface_number=interface.bInterfaceNumber,
                       interface_class=interface.bInterfaceClass,
                       interface_subclass=interface.bInterfaceSubClass,
                       interface_protocol=interface.bInterfaceProtocol,
                       configuration=config.bConfigurationValue,
                       transport='libusb')


class UsbLink:
    def __init__(self, adapter, device, input_endpoint, output_endpoint, *,
                 interface_number=None, interface_class=None, interface_subclass=None,
                 interface_protocol=None, configuration=None, transport=None):
        self.adapter = adapter
        self.device = device
        self.input_endpoint = input_endpoint
        self.output_endpoint = output_endpoint
        self.interface_number = interface_number
        self.interface_class = interface_class
        self.interface_subclass = interface_subclass
        self.interface_protocol = interface_protocol
        self.configuration = configuration
        self.transport = transport

    def read(self, timeout_ms, *, size=READ_SIZE):
        data = self.adapter.invoke(self.device.read, self.input_endpoint, size, timeout=timeout_ms)
        return bytes(data)

    def write(self, data, timeout_ms):
        written = self.adapter.invoke(self.device.write, self.output_endpoint, data, timeout=timeout_ms)
        if written != len(data):
            raise TransportError("Short USB bulk write")

    def reset_bulk_endpoints(self):
        if getattr(self.device, '_i30_direct_bulk', False) is True:
            self.device.reset_bulk_endpoints()
        else:
            for endpoint in (self.input_endpoint, self.output_endpoint):
                self.adapter.invoke(self.device.clear_halt, endpoint)

    def close(self):
        if getattr(self.device, '_i30_direct_bulk', False) is True:
            self.device.close()
        else:
            self.adapter.dispose(self.device)
