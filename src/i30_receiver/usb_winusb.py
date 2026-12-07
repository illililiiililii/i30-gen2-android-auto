"""Direct access to the Windows AOA interface selected from USB descriptors.

Keep the Samsung custom binding and use the Windows-registered WinUSB
interface for other composite AOA devices.
"""

from __future__ import annotations

import ctypes
from functools import cache
import sys
from uuid import UUID

from .transport import Disconnected, InterfaceNotReady, Timeout, TransportError

SAMSUNG_AOA_INTERFACE_GUID = '{C3516FF6-1B2B-426D-A2D9-7A1B1634AA0A}'
DIGCF_PRESENT = 0x2
DIGCF_DEVICEINTERFACE = 0x10
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2
OPEN_EXISTING = 0x3
FILE_FLAG_OVERLAPPED = 0x40000000
PIPE_TRANSFER_TIMEOUT = 0x3
ERROR_NO_MORE_ITEMS = 259
ERROR_INVALID_PARAMETER = 87
ERROR_SEM_TIMEOUT = 121
ERROR_OPERATION_ABORTED = 995
ERROR_GEN_FAILURE = 31
ERROR_DEVICE_NOT_CONNECTED = 1167
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0x0
WAIT_TIMEOUT = 0x102
DEFAULT_TIMEOUT_MS = 15000


class _Guid(ctypes.Structure):
    _fields_ = [
        ('Data1', ctypes.c_uint32),
        ('Data2', ctypes.c_uint16),
        ('Data3', ctypes.c_uint16),
        ('Data4', ctypes.c_ubyte * 8),
    ]


class _InterfaceData(ctypes.Structure):
    _fields_ = [
        ('cbSize', ctypes.c_uint32),
        ('InterfaceClassGuid', _Guid),
        ('Flags', ctypes.c_uint32),
        ('Reserved', ctypes.c_void_p),
    ]


class _InterfaceDetail(ctypes.Structure):
    _fields_ = [
        ('cbSize', ctypes.c_uint32),
        ('DevicePath', ctypes.c_wchar * 1),
    ]


class _PipeInformation(ctypes.Structure):
    _fields_ = [
        ('PipeType', ctypes.c_uint32),
        ('EndpointAddress', ctypes.c_ubyte),
        ('Interval', ctypes.c_uint16),
        ('MaximumPacketSize', ctypes.c_uint16),
    ]


class _SetupPacket(ctypes.Structure):
    _fields_ = [
        ('RequestType', ctypes.c_ubyte),
        ('Request', ctypes.c_ubyte),
        ('Value', ctypes.c_ushort),
        ('Index', ctypes.c_ushort),
        ('Length', ctypes.c_ushort),
    ]


class _Overlapped(ctypes.Structure):
    _fields_ = [
        ('Internal', ctypes.c_void_p),
        ('InternalHigh', ctypes.c_void_p),
        ('Offset', ctypes.c_uint32),
        ('OffsetHigh', ctypes.c_uint32),
        ('hEvent', ctypes.c_void_p),
    ]


def _guid_from_text(text):
    raw = UUID(text.strip('{}')).bytes_le
    return _Guid(
        int.from_bytes(raw[0:4], 'little'),
        int.from_bytes(raw[4:6], 'little'),
        int.from_bytes(raw[6:8], 'little'),
        (ctypes.c_ubyte * 8)(*raw[8:16]),
    )


def interface_paths(guid_text=SAMSUNG_AOA_INTERFACE_GUID):
    """List present WinUSB device interface paths for an interface GUID."""
    if sys.platform != 'win32':
        return []
    setup = ctypes.WinDLL('setupapi', use_last_error=True)
    setup.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_Guid), ctypes.c_wchar_p,
                                           ctypes.c_void_p, ctypes.c_uint32]
    setup.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setup.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.POINTER(_Guid), ctypes.c_uint32,
                                                  ctypes.POINTER(_InterfaceData)]
    setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_InterfaceData), ctypes.c_void_p,
        ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
    setup.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    guid = _guid_from_text(guid_text)
    handle = setup.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    invalid = ctypes.c_void_p(-1).value
    if not handle or handle == invalid:
        error = ctypes.get_last_error()
        raise InterfaceNotReady(f'WinUSB interface enumeration failed [native={error}]')
    paths = []
    try:
        index = 0
        while True:
            data = _InterfaceData()
            data.cbSize = ctypes.sizeof(_InterfaceData)
            if not setup.SetupDiEnumDeviceInterfaces(handle, None, ctypes.byref(guid), index,
                                                     ctypes.byref(data)):
                error = ctypes.get_last_error()
                if error == ERROR_NO_MORE_ITEMS:
                    break
                raise InterfaceNotReady(
                    f'WinUSB interface enumeration stopped [native={error}]')
            required = ctypes.c_uint32(0)
            setup.SetupDiGetDeviceInterfaceDetailW(handle, ctypes.byref(data), None, 0,
                                                   ctypes.byref(required), None)
            if required.value:
                buffer = ctypes.create_string_buffer(required.value)
                detail = ctypes.cast(buffer, ctypes.POINTER(_InterfaceDetail))
                detail.contents.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
                if not setup.SetupDiGetDeviceInterfaceDetailW(handle, ctypes.byref(data), detail,
                                                              required.value,
                                                              ctypes.byref(required), None):
                    error = ctypes.get_last_error()
                    raise InterfaceNotReady(
                        f'WinUSB interface path lookup failed [native={error}]')
                paths.append(ctypes.wstring_at(
                    ctypes.addressof(detail.contents) + _InterfaceDetail.DevicePath.offset))
            index += 1
    finally:
        setup.SetupDiDestroyDeviceInfoList(handle)
    return paths


def _registered_winusb_guids(hardware_id):
    """Read the interface GUIDs for the exact standard MI hardware ID."""
    import winreg

    key = rf'SYSTEM\CurrentControlSet\Enum\USB\{hardware_id}'
    guids = set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as instances:
            count, _, _ = winreg.QueryInfoKey(instances)
            for index in range(count):
                try:
                    with winreg.OpenKey(instances, winreg.EnumKey(instances, index)) as device:
                        service, _ = winreg.QueryValueEx(device, 'Service')
                        if not isinstance(service, str) or service.casefold() != 'winusb':
                            continue
                        with winreg.OpenKey(device, 'Device Parameters') as parameters:
                            for field in ('DeviceInterfaceGUIDs', 'DeviceInterfaceGUID'):
                                try:
                                    values, _ = winreg.QueryValueEx(parameters, field)
                                except FileNotFoundError:
                                    continue
                                if isinstance(values, str):
                                    values = [values]
                                if not isinstance(values, list):
                                    continue
                                for value in values:
                                    try:
                                        guids.add('{' + str(UUID(value.strip('{}'))) + '}')
                                    except (AttributeError, ValueError):
                                        continue
                except FileNotFoundError:
                    continue
    except FileNotFoundError:
        pass  # A non-present or differently bound MI has no direct path.
    return sorted(guids)


def open_aoa_bulk_handle(*, vendor, product, address, interface_number,
                         input_endpoint, output_endpoint):
    """Open the live registered AOA interface, without trying an ADB path."""
    identity = f'vid_{vendor:04x}&pid_{product:04x}'
    hardware_id = f'{identity}&mi_{interface_number:02x}'
    hardware_ids = {hardware_id}
    if interface_number == 0:
        hardware_ids.add(identity + '&ms_comp_mtp&samsung_android')

    # The prior Samsung INF uses a custom devnode instead of MI_00.
    try:
        guids = set(_registered_winusb_guids(hardware_id)) | {SAMSUNG_AOA_INTERFACE_GUID}
    except OSError as exc:
        raise InterfaceNotReady(f'Cannot read the WinUSB binding for {hardware_id}: {exc}') from exc
    paths = {}
    for guid in sorted(guids):
        for path in interface_paths(guid):
            parts = path.lower().split('#')
            if len(parts) >= 4 and parts[1] in hardware_ids:
                # Allow different GUID aliases of the same live device interface.
                paths.setdefault(tuple(parts[1:3]), path)
    if not paths:
        raise InterfaceNotReady(f'No live WinUSB AOA path for {hardware_id}')
    if len(paths) > 1:
        raise InterfaceNotReady(f'Multiple live WinUSB AOA paths for {hardware_id}')
    return WinUsbBulkHandle(next(iter(paths.values())), address, input_endpoint, output_endpoint)


class WinUsbBulkHandle:
    """File-like bulk endpoint handle matching the PyUSB device.read/write seam."""

    _i30_direct_bulk = True

    def __init__(self, path, address, input_endpoint, output_endpoint):
        self.path = path
        self.address = address
        self.input_endpoint = input_endpoint
        self.output_endpoint = output_endpoint
        self._closed = True
        self._file_handle = None
        self._interface_handle = None
        self._pipe_timeouts = {}
        self._open()

    @staticmethod
    @cache
    def _api():
        # Reuse the Win32 bindings; opening a new device only changes its handles.
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                         ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                         ctypes.c_void_p]
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        winusb = ctypes.WinDLL('winusb.dll', use_last_error=True)
        winusb.WinUsb_Initialize.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        winusb.WinUsb_Initialize.restype = ctypes.c_long
        winusb.WinUsb_Free.argtypes = [ctypes.c_void_p]
        winusb.WinUsb_Free.restype = ctypes.c_long
        winusb.WinUsb_QueryPipe.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_ubyte,
                                            ctypes.POINTER(_PipeInformation)]
        winusb.WinUsb_QueryPipe.restype = ctypes.c_long
        winusb.WinUsb_SetPipePolicy.argtypes = [ctypes.c_void_p, ctypes.c_ubyte,
                                                ctypes.c_uint32, ctypes.c_uint32,
                                                ctypes.c_void_p]
        winusb.WinUsb_SetPipePolicy.restype = ctypes.c_long
        winusb.WinUsb_ReadPipe.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_void_p,
                                           ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                           ctypes.c_void_p]
        winusb.WinUsb_ReadPipe.restype = ctypes.c_long
        winusb.WinUsb_WritePipe.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_void_p,
                                            ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                            ctypes.c_void_p]
        winusb.WinUsb_WritePipe.restype = ctypes.c_long
        for operation in (winusb.WinUsb_ResetPipe, winusb.WinUsb_FlushPipe):
            operation.argtypes = [ctypes.c_void_p, ctypes.c_ubyte]
            operation.restype = ctypes.c_long
        winusb.WinUsb_ControlTransfer.argtypes = [
            ctypes.c_void_p, _SetupPacket, ctypes.c_void_p, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        winusb.WinUsb_ControlTransfer.restype = ctypes.c_long
        kernel32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_wchar_p]
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        kernel32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.CancelIoEx.restype = ctypes.c_long
        kernel32.GetOverlappedResult.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_Overlapped), ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_int]
        kernel32.GetOverlappedResult.restype = ctypes.c_long
        return kernel32, winusb

    def _open(self):
        kernel32, winusb = self._api()
        handle = kernel32.CreateFileW(self.path, GENERIC_READ | GENERIC_WRITE,
                                      FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                                      OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        invalid = ctypes.c_void_p(-1).value
        if not handle or handle == invalid:
            error = ctypes.get_last_error()
            raise InterfaceNotReady(f'AOA WinUSB interface open failed [native={error}]')
        self._file_handle = ctypes.c_void_p(handle)
        self._closed = False
        interface = ctypes.c_void_p()
        if not winusb.WinUsb_Initialize(self._file_handle, ctypes.byref(interface)):
            error = ctypes.get_last_error()
            self.close()
            raise InterfaceNotReady(f'AOA WinUSB initialization failed [native={error}]')
        self._interface_handle = interface
        try:
            endpoints = set()
            for index in range(16):
                pipe = _PipeInformation()
                if not winusb.WinUsb_QueryPipe(interface, 0, index, ctypes.byref(pipe)):
                    error = ctypes.get_last_error()
                    if error in (ERROR_NO_MORE_ITEMS, ERROR_INVALID_PARAMETER):
                        break
                    raise InterfaceNotReady(f'WinUSB pipe query failed [native={error}]')
                if pipe.EndpointAddress:
                    endpoints.add(pipe.EndpointAddress)
            expected = {self.input_endpoint, self.output_endpoint}
            if not expected.issubset(endpoints):
                raise InterfaceNotReady('AOA WinUSB interface has unexpected bulk endpoints')
            self._set_timeout(self.input_endpoint, DEFAULT_TIMEOUT_MS)
            self._set_timeout(self.output_endpoint, DEFAULT_TIMEOUT_MS)
        except Exception:
            self.close()
            raise

    def _set_timeout(self, endpoint, timeout_ms):
        if self._closed or self._interface_handle is None:
            raise Disconnected('AOA WinUSB interface is closed')
        timeout = ctypes.c_uint32(max(0, int(timeout_ms)))
        # Pipe policy persists on the handle. Consecutive reads at the same
        # timeout need only issue the data operation, even while polling a NAK.
        if self._pipe_timeouts.get(endpoint) == timeout.value:
            return
        _, winusb = self._api()
        if not winusb.WinUsb_SetPipePolicy(self._interface_handle, endpoint,
                                           PIPE_TRANSFER_TIMEOUT,
                                           ctypes.sizeof(timeout),
                                           ctypes.byref(timeout)):
            error = ctypes.get_last_error()
            raise TransportError(f'WinUSB pipe timeout setup failed on endpoint '
                                 f'{endpoint:#04x} at {timeout.value} ms [native={error}]',
                                 native_error=error)
        self._pipe_timeouts[endpoint] = timeout.value

    @staticmethod
    def _transfer_failure(operation, error, endpoint=None):
        detail = f' [native={error}]'
        if error in (ERROR_SEM_TIMEOUT, ERROR_OPERATION_ABORTED):
            return Timeout(f'USB {operation} timed out{detail}', native_error=error)
        if error in (ERROR_GEN_FAILURE, ERROR_DEVICE_NOT_CONNECTED):
            return Disconnected(f'USB device removed during {operation}{detail}', native_error=error)
        pipe = '' if endpoint is None else f' on endpoint {endpoint:#04x}'
        return TransportError(f'USB {operation} failed{pipe}{detail}', native_error=error)

    def control_transfer(self, kind, request, value, index, length, data=b'',
                         timeout=DEFAULT_TIMEOUT_MS, **_kwargs):
        if self._closed or self._interface_handle is None:
            raise Disconnected('AOA WinUSB interface is closed')
        if not 0 <= length <= 0xffff:
            raise TransportError('Invalid USB control transfer length')
        payload = bytes(data)
        if kind & 0x80:
            if payload:
                raise TransportError('USB control IN already has payload data')
            buffer = ctypes.create_string_buffer(length)
            buffer_length = length
        else:
            if len(payload) != length:
                raise TransportError('USB control OUT payload length mismatch')
            buffer = (ctypes.c_ubyte * len(payload)).from_buffer_copy(payload)
            buffer_length = len(payload)
        packet = _SetupPacket(kind & 0xff, request & 0xff, value & 0xffff,
                              index & 0xffff, length & 0xffff)
        timeout_ms = max(0, int(timeout))
        kernel32, winusb = self._api()
        invalid = ctypes.c_void_p(-1).value
        event = kernel32.CreateEventW(None, True, False, None)
        if not event or event == invalid:
            error = ctypes.get_last_error()
            raise self._transfer_failure('control transfer', error)
        overlapped = _Overlapped()
        overlapped.hEvent = event
        transferred = ctypes.c_uint32(0)
        pending = False
        try:
            started = winusb.WinUsb_ControlTransfer(
                self._interface_handle, packet, buffer, buffer_length,
                ctypes.byref(transferred), ctypes.byref(overlapped))
            if not started:
                error = ctypes.get_last_error()
                if error != ERROR_IO_PENDING:
                    raise self._transfer_failure('control transfer', error)
                pending = True
                wait = kernel32.WaitForSingleObject(event, timeout_ms)
                if wait == WAIT_TIMEOUT:
                    raise Timeout('USB control transfer timed out')
                if wait != WAIT_OBJECT_0:
                    error = ctypes.get_last_error()
                    raise TransportError(f'USB control transfer wait failed [native={error}]', native_error=error)
                completed = kernel32.GetOverlappedResult(
                    self._file_handle, ctypes.byref(overlapped), ctypes.byref(transferred), True)
                pending = False
                if not completed:
                    error = ctypes.get_last_error()
                    raise self._transfer_failure('control transfer', error)
            if kind & 0x80:
                return bytes(buffer.raw[:transferred.value])
            return transferred.value
        finally:
            if pending:
                # Cancellation only requests completion. Keep the buffer, event,
                # and OVERLAPPED alive even if the request completed before cancel.
                kernel32.CancelIoEx(self._file_handle, ctypes.byref(overlapped))
                kernel32.GetOverlappedResult(self._file_handle, ctypes.byref(overlapped),
                                             ctypes.byref(transferred), True)
            kernel32.CloseHandle(event)

    def read(self, endpoint, size, timeout=DEFAULT_TIMEOUT_MS, **_kwargs):
        if endpoint != self.input_endpoint or not 0 < size <= 0x8000:
            raise TransportError('Unknown AOA input endpoint or packet size')
        self._set_timeout(endpoint, timeout)
        buffer = ctypes.create_string_buffer(size)
        transferred = ctypes.c_uint32(0)
        _, winusb = self._api()
        if not winusb.WinUsb_ReadPipe(self._interface_handle, endpoint, buffer, size,
                                      ctypes.byref(transferred), None):
            raise self._transfer_failure('bulk read', ctypes.get_last_error(), endpoint)
        return bytes(buffer.raw[:transferred.value])

    def write(self, endpoint, data, timeout=DEFAULT_TIMEOUT_MS, **_kwargs):
        if endpoint != self.output_endpoint:
            raise TransportError('Unknown AOA output endpoint')
        payload = bytes(data)
        self._set_timeout(endpoint, timeout)
        buffer = (ctypes.c_ubyte * len(payload)).from_buffer_copy(payload)
        transferred = ctypes.c_uint32(0)
        _, winusb = self._api()
        if not winusb.WinUsb_WritePipe(self._interface_handle, endpoint, buffer, len(payload),
                                       ctypes.byref(transferred), None):
            raise self._transfer_failure('bulk write', ctypes.get_last_error(), endpoint)
        return transferred.value

    def reset_bulk_endpoints(self):
        if self._closed or self._interface_handle is None:
            raise Disconnected('AOA WinUSB interface is closed')
        _, winusb = self._api()
        for endpoint in (self.input_endpoint, self.output_endpoint):
            if not winusb.WinUsb_ResetPipe(self._interface_handle, endpoint):
                raise self._transfer_failure('pipe reset', ctypes.get_last_error(), endpoint)
        if not winusb.WinUsb_FlushPipe(self._interface_handle, self.input_endpoint):
            raise self._transfer_failure('input flush', ctypes.get_last_error(), self.input_endpoint)

    def close(self):
        if self._closed:
            return
        self._closed = True
        interface, file_handle = self._interface_handle, self._file_handle
        self._interface_handle = self._file_handle = None
        self._pipe_timeouts.clear()
        kernel32, winusb = self._api()
        if interface is not None:
            winusb.WinUsb_Free(interface)
        if file_handle is not None:
            kernel32.CloseHandle(file_handle)
