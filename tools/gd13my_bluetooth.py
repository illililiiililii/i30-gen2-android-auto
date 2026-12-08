"""Virtual Parrot control link on the GD13MY .061 COM4 UART."""

import re
import sys
from collections import Counter


class VirtualParrot:
    """Model the UART startup exchange without a Bluetooth radio or profiles."""

    RESET_PIN = 1 << (92 % 32)
    IRQ_PIN = 1 << 28
    STARTUP = b'\r\n*PSTU\r\n'
    COMMAND = re.compile(rb'AT([*+][A-Z0-9]+)?([=?].*)?')
    NUMBERS = re.compile(rb'-?\d{1,5}(?:,-?\d{1,5})*')
    # Numeric arguments expected by stock TIMBRE_PARAM.dat.
    TIMBRE = {b'*PALGOSELECT': 1, b'*PALGOSETMIC': 1, b'+VGM': 1, b'*PALGOSELECTRX': 1,
              b'*PALGOCOMPRESSOR': 1, b'*PALGOAECDELAY': 1, b'*PALGOMICDIST': 1, b'*PALGONOISECOMFORT': 1,
              b'*PALGONRRX': 1, b'*PALGONR': 3, b'*PALGOTXEQ': 9, b'*PALGORX': 2, b'*PALGOAEC': 2,
              b'*PALGOADC': 2, b'*PALGORXEQ': 9}

    def __init__(self):
        self.uart = None
        self.enabled = True
        self.state = 'waiting for guest reset'
        self.startup_count = 0
        self.commands = Counter()
        self.audio_options = {}
        self.line = bytearray()
        self.line_overflow = False
        self.ready_at = None

    def connect_board(self, uart, gpio1, gpio3):
        self.uart = uart
        uart.peer = self.receive
        # The stock driver configures GPIO28 for rising-edge interrupts.
        uart.irq_changed = lambda pending: gpio1.set_input(self.IRQ_PIN, pending)
        gpio3.write(0x3c, 4, self.RESET_PIN)
        gpio3.output_changed = self.reset_output
        uart.update_irq()

    def configure(self, enabled):
        if self.enabled == enabled:
            return
        self.enabled = enabled
        self.uart.peer = self.receive if enabled else None
        self.clear_link()
        self.state = 'waiting for guest reset' if enabled else 'disconnected'

    def clear_link(self):
        self.ready_at = None
        self.line.clear()
        self.line_overflow = False
        self.audio_options.clear()
        self.uart.rx.clear()
        self.uart.overrun = False
        self.uart.update_irq()

    def reset_output(self, changed, value):
        if not self.enabled or not changed & self.RESET_PIN:
            return
        if not value & self.RESET_PIN:
            self.clear_link()
            self.state = 'reset asserted'
        elif self.state == 'reset asserted':
            self.state = 'booting'

    def service(self, ticks, hz):
        if self.state != 'booting':
            return
        if self.ready_at is None:
            self.ready_at = ticks + hz // 4
        if ticks >= self.ready_at and self.uart.fcr & 1:
            if self.uart.receive(self.STARTUP) == len(self.STARTUP):
                self.startup_count += 1
                self.state = 'UART ready'
            else:
                self.state = 'startup overrun'

    def receive(self, byte):
        if self.state != 'UART ready':
            return
        if byte in (10, 13):
            command = self.COMMAND.fullmatch(self.line)
            if command and not self.line_overflow:
                # Log command names only. Data can contain pairing or phone metadata.
                name, arguments = command.groups()
                self.commands[name.decode('ascii') if name else 'AT'] += 1
                self.handle_command(name, arguments)
            self.line.clear()
            self.line_overflow = False
        elif len(self.line) < 96:
            self.line.append(byte)
        else:
            self.line_overflow = True

    def handle_command(self, name, arguments):
        if name is None and arguments is None:
            self.uart.receive(b'\r\nOK\r\n')
        elif name == b'*POFF' and arguments is None:
            self.uart.receive(b'\r\n*POFF:END\r\n')
            self.state = 'powered off'
        elif name in self.TIMBRE and arguments and arguments.startswith(b'='):
            data = arguments[1:]
            if self.NUMBERS.fullmatch(data):
                values = tuple(map(int, data.split(b',')))
                if len(values) == self.TIMBRE[name] and all(-32768 <= value <= 32767 for value in values):
                    self.audio_options[name] = values
                    self.uart.receive(b'\r\nOK\r\n')
                    return
            self.uart.receive(b'\r\nERROR\r\n')

    def status(self):
        return {'state': self.state, 'startup_events': self.startup_count,
                'rx_bytes': self.uart.read_bytes, 'tx_bytes': self.uart.written_bytes,
                'uart_overrun_bytes': self.uart.dropped_bytes, 'at_commands': dict(self.commands),
                'configured_audio_options': len(self.audio_options)}


def host_radio_status():
    """Inspect local Windows Classic radio handles without enumerating remote devices."""
    if sys.platform != 'win32':
        return None

    import ctypes
    from ctypes import wintypes

    class FindParams(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD)]

    bluetooth = ctypes.WinDLL('bthprops.cpl', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32')
    bluetooth.BluetoothFindFirstRadio.argtypes = [ctypes.POINTER(FindParams), ctypes.POINTER(wintypes.HANDLE)]
    bluetooth.BluetoothFindFirstRadio.restype = wintypes.HANDLE
    bluetooth.BluetoothFindNextRadio.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE)]
    bluetooth.BluetoothFindNextRadio.restype = wintypes.BOOL
    for function in (bluetooth.BluetoothFindRadioClose, bluetooth.BluetoothIsConnectable,
                     bluetooth.BluetoothIsDiscoverable, kernel.CloseHandle):
        function.argtypes = [wintypes.HANDLE]
        function.restype = wintypes.BOOL

    radio = wintypes.HANDLE()
    params = FindParams(ctypes.sizeof(FindParams))
    iterator = bluetooth.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(radio))
    if not iterator:
        error = ctypes.get_last_error()
        if error != 259:  # ERROR_NO_MORE_ITEMS.
            raise ctypes.WinError(error)
        return []
    radios = []
    try:
        while True:
            try:
                radios.append({'connectable': bool(bluetooth.BluetoothIsConnectable(radio)),
                               'discoverable': bool(bluetooth.BluetoothIsDiscoverable(radio))})
            finally:
                kernel.CloseHandle(radio)
            if not bluetooth.BluetoothFindNextRadio(iterator, ctypes.byref(radio)):
                error = ctypes.get_last_error()
                if error != 259:
                    raise ctypes.WinError(error)
                return radios
    finally:
        bluetooth.BluetoothFindRadioClose(iterator)
