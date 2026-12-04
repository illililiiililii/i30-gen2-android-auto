import ctypes
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from i30_receiver.transport import Timeout, TransportError
from i30_receiver.usb_winusb import ERROR_SEM_TIMEOUT, WinUsbBulkHandle


class WinUsbPipeTimeoutTests(unittest.TestCase):
    def setUp(self):
        with patch.object(WinUsbBulkHandle, '_open'):
            self.handle = WinUsbBulkHandle('test', 1, 0x81, 0x01)
        self.handle._closed = False
        self.handle._interface_handle = object()
        self.winusb = Mock()
        self.handle._api = Mock(return_value=(Mock(), self.winusb))

    def test_input_polls_keep_reading_after_timeout_without_resetting_policy(self):
        def read(_handle, _endpoint, buffer, _length, transferred, _overlapped):
            if self.winusb.WinUsb_ReadPipe.call_count == 1:
                return False
            buffer[0] = b'v'
            ctypes.cast(transferred, ctypes.POINTER(ctypes.c_uint32))[0] = 1
            return True

        self.winusb.WinUsb_ReadPipe.side_effect = read
        with patch('ctypes.get_last_error', return_value=ERROR_SEM_TIMEOUT, create=True):
            with self.assertRaises(Timeout):
                self.handle.read(0x81, 512, timeout=15)
        self.assertEqual(self.handle.read(0x81, 512, timeout=15), b'v')
        self.winusb.WinUsb_SetPipePolicy.assert_called_once()
        self.assertEqual(self.winusb.WinUsb_ReadPipe.call_count, 2)

    def test_policy_is_per_pipe_and_a_failed_change_can_be_retried(self):
        self.winusb.WinUsb_SetPipePolicy.side_effect = [True, True, False, True]
        self.handle._set_timeout(0x81, 15)
        self.handle._set_timeout(0x01, 15)
        with patch('ctypes.get_last_error', return_value=22, create=True):
            with self.assertRaisesRegex(TransportError, '0x81 at 20 ms') as failed:
                self.handle.read(0x81, 512, timeout=20)
        self.assertEqual(failed.exception.native_error, 22)
        self.winusb.WinUsb_ReadPipe.assert_not_called()
        self.handle._set_timeout(0x81, 15)
        self.handle._set_timeout(0x81, 20)
        self.handle._set_timeout(0x81, 20)
        self.assertEqual(self.winusb.WinUsb_SetPipePolicy.call_count, 4)


if __name__ == '__main__':
    unittest.main()
