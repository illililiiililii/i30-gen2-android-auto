"""Run the linked CE ARM DSP admission probe with Device Manager API doubles."""

import argparse
from pathlib import Path
import re

from emulate_ce_usb import Machine, RAM


class AdmissionProbe(Machine):
    def __init__(self, executable, registered, failing_close):
        super().__init__(executable)
        self.registered = registered
        self.failing_close = failing_close
        self.looked_up = []
        self.closed = []
        self.handles = {}
        self.logs = []

    def FindFirstDevice(self, search_type, name, info, *_):
        assert search_type == 0 and self.word(info) == 1584
        name = self.text(name)
        assert name in ('VID1:', 'DSP1:')
        self.looked_up.append(name)
        if name not in self.registered:
            return 0xffffffff
        handle = len(self.looked_up)
        self.handles[handle] = name
        self.put(info + 4, 0x90000000)  # Borrowed device handle.
        return handle

    def FindClose(self, handle, *_):
        name = self.handles[handle]
        self.closed.append(name)
        if self.failing_close == name:
            return 0
        self.handles.pop(handle)
        return 1

    def GetLastError(self, *_):
        return 6

    def memset(self, address, byte, length, *_):
        self.cpu.mem_write(address, bytes([byte]) * length)
        return address

    def lstrcmpW(self, first, second, *_):
        return int(self.text(first) != self.text(second))

    def wsprintfW(self, output, fmt, name, step, error, *_):
        pattern = self.text(fmt).replace('%lu', '%d')
        fields = (self.text(name), self.text(step), error) if '%d' in pattern else self.text(name)
        self.cpu.mem_write(output, ((pattern % fields) + '\0').encode('utf-16le'))
        return 0

    def OutputDebugStringW(self, message, *_):
        self.logs.append(self.text(message))
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    names = ('VID1:', 'DSP1:')
    cases = (
        ('', names, None, 0, names[:1], names[:1]),
        ('--admission', names, None, 3, names, names),
        ('--admission', (), None, 1, names[:1], ()),
        ('--admission', names[:1], None, 1, names, names[:1]),
        ('--admission', names, 'VID1:', 2, names[:1], names[:1]),
        ('--admission', names, 'DSP1:', 2, names, names),
        ('--decode', names, None, 4, (), ()),
    )
    linker_map = (args.folder / 'dsp.map').read_text()
    entry = int(re.search(r'^\s*\w+:\w+\s+WinMain\s+([0-9a-fA-F]+)\s', linker_map, re.MULTILINE)[1], 16)
    for command, registered, fail, status, lookups, closes in cases:
        probe = AdmissionProbe(args.folder / 'i30-dsp-sdk-probe.exe', registered, fail)
        probe.cpu.mem_write(RAM, (command + '\0').encode('utf-16le'))
        assert probe.run(entry - probe.base, (0, 0, RAM, 0)) == status, (command, registered, probe.logs)
        assert tuple(probe.looked_up) == lookups and tuple(probe.closed) == closes
        assert list(probe.handles.values()) == ([fail] if fail else [])
        assert not probe.calls['CloseHandle']
        if status == 3:
            assert any('H.264 disabled' in line for line in probe.logs)
        if status in (1, 2):
            assert probe.logs[-1].endswith('GetLastError=6\r\n')
    print(f'CE ARM DSP admission: {len(cases)} Device Manager scenarios passed')


if __name__ == '__main__':
    main()
