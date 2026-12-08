"""Read the busiest Windows GPU engine belonging to the desktop viewer."""

import ctypes
from ctypes import wintypes
from os import getpid


class CounterValue(ctypes.Structure):
    _fields_ = [('status', wintypes.DWORD), ('double_value', ctypes.c_double)]


class CounterItem(ctypes.Structure):
    _fields_ = [('name', wintypes.LPWSTR), ('value', CounterValue)]


class GpuEngineUsage:
    MORE_DATA = 0x800007d2
    DOUBLE = 0x200
    MAX_BUFFER = 4 * 1024 * 1024

    def __init__(self):
        pointer = ctypes.POINTER
        handle, dword = wintypes.HANDLE, wintypes.DWORD
        self.api = ctypes.WinDLL('pdh')
        self.query, self.counter = handle(), handle()
        self.pid_prefix = f'pid_{getpid()}_'
        definitions = {
            'PdhOpenQueryW': (wintypes.LPCWSTR, ctypes.c_size_t, pointer(handle)),
            'PdhAddEnglishCounterW': (handle, wintypes.LPCWSTR, ctypes.c_size_t, pointer(handle)),
            'PdhCollectQueryData': (handle,),
            'PdhGetFormattedCounterArrayW': (handle, dword, pointer(dword), pointer(dword), ctypes.c_void_p),
            'PdhCloseQuery': (handle,),
        }
        for name, signature in definitions.items():
            function = getattr(self.api, name)
            function.argtypes = signature
            function.restype = dword
        status = self.api.PdhOpenQueryW(None, 0, ctypes.byref(self.query))
        if not status:
            status = self.api.PdhAddEnglishCounterW(
                self.query, r'\GPU Engine(*)\Utilization Percentage', 0, ctypes.byref(self.counter)
            )
        if status:
            self.close()
            raise OSError(f'GPU Engine performance counter is unavailable ({status:#x})')

    def sample(self):
        if not self.query or self.api.PdhCollectQueryData(self.query):
            return None
        size, count = wintypes.DWORD(), wintypes.DWORD()
        array = self.api.PdhGetFormattedCounterArrayW
        status = array(self.counter, self.DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
        if status != self.MORE_DATA or not 0 < size.value <= self.MAX_BUFFER:
            return None
        buffer = ctypes.create_string_buffer(size.value)
        if array(self.counter, self.DOUBLE, ctypes.byref(size), ctypes.byref(count), buffer):
            return None
        if count.value * ctypes.sizeof(CounterItem) > len(buffer):
            return None
        items = (CounterItem * count.value).from_buffer(buffer)
        return max((item.value.double_value for item in items
                    if item.value.status in (0, 1) and 0 <= item.value.double_value <= 100
                    and item.name and item.name.startswith(self.pid_prefix)),
                   default=None)

    def close(self):
        if self.query:
            self.api.PdhCloseQuery(self.query)
            self.query = wintypes.HANDLE()
