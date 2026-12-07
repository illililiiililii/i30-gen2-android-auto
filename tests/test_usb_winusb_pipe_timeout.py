import ctypes
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from i30_receiver.transport import Disconnected, Timeout, TransportError
from i30_receiver.usb_winusb import (ERROR_DEVICE_NOT_CONNECTED, ERROR_IO_PENDING, ERROR_SEM_TIMEOUT,
                                     WAIT_OBJECT_0, WAIT_TIMEOUT, WinUsbBulkHandle, _Overlapped)


class WinUsbPipeTimeoutTests(unittest.TestCase):
    def setUp(self):
        with patch.object(WinUsbBulkHandle, '_open'):
            self.handle = WinUsbBulkHandle('test', 1, 0x81, 0x01)
        self.handle._closed = False
        self.handle._interface_handle = object()
        self.handle._file_handle = object()
        self.kernel = Mock()
        self.kernel.CreateEventW.return_value = 123
        self.winusb = Mock()
        self.handle._api = Mock(return_value=(self.kernel, self.winusb))

    def test_input_polls_keep_reading_after_timeout_without_resetting_policy(self):
        def read(_handle, _endpoint, buffer, _length, transferred, _overlapped):
            if self.winusb.WinUsb_ReadPipe.call_count == 1:
                return False
            buffer[0] = b'v'
            ctypes.cast(transferred, ctypes.POINTER(ctypes.c_uint32))[0] = 1
            return True

        self.winusb.WinUsb_ReadPipe.side_effect = read
        with patch('ctypes.get_last_error', return_value=ERROR_SEM_TIMEOUT, create=True):
            with self.assertRaises(Timeout) as failed:
                self.handle.read(0x81, 512, timeout=15)
        self.assertEqual(failed.exception.native_error, ERROR_SEM_TIMEOUT)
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

    def test_recovery_resets_only_the_accessor_endpoints_and_flushes_input(self):
        interface = self.handle._interface_handle
        self.handle.reset_bulk_endpoints()
        self.assertEqual(self.winusb.mock_calls, [call.WinUsb_ResetPipe(interface, 0x81),
                                                call.WinUsb_ResetPipe(interface, 0x01),
                                                call.WinUsb_FlushPipe(interface, 0x81)])

    def test_pending_control_transfer_is_drained_before_closing_event(self):
        for wait, failure, cancel_result, completed in (
                (WAIT_TIMEOUT, Timeout, True, False), (WAIT_TIMEOUT, Timeout, False, True),
                (0xffffffff, TransportError, True, False)):
            with self.subTest(wait=wait, cancel_result=cancel_result):
                self.kernel.reset_mock()
                buffers = []

                def start(_interface, _packet, buffer, _size, _count, condition):
                    buffers.extend((ctypes.addressof(buffer), ctypes.addressof(condition._obj)))
                    return False

                def finish(file, condition, _count, blocking):
                    self.assertIs(file, self.handle._file_handle)
                    self.assertTrue(blocking)
                    self.assertEqual(ctypes.addressof(condition._obj), buffers[1])
                    self.assertEqual(ctypes.cast(condition, ctypes.POINTER(_Overlapped)).contents.hEvent, 123)
                    self.assertEqual(ctypes.string_at(buffers[0], 1), b'x')
                    self.kernel.CloseHandle.assert_not_called()
                    return completed

                self.winusb.WinUsb_ControlTransfer.side_effect = start
                self.kernel.WaitForSingleObject.return_value = wait
                self.kernel.CancelIoEx.return_value = cancel_result
                self.kernel.GetOverlappedResult.side_effect = finish
                with patch('ctypes.get_last_error', side_effect=[ERROR_IO_PENDING, 6] if wait != WAIT_TIMEOUT
                           else [ERROR_IO_PENDING], create=True):
                    with self.assertRaises(failure) as failed:
                        self.handle.control_transfer(0x40, 52, 0, 0, 1, b'x', timeout=4)
                if wait != WAIT_TIMEOUT:
                    self.assertEqual(failed.exception.native_error, 6)
                self.assertEqual([call[0] for call in self.kernel.mock_calls],
                                 ['CreateEventW', 'WaitForSingleObject', 'CancelIoEx',
                                  'GetOverlappedResult', 'CloseHandle'])

    def test_pending_control_disconnect_returns_after_completion_without_cancel(self):
        self.winusb.WinUsb_ControlTransfer.return_value = False
        self.kernel.WaitForSingleObject.return_value = WAIT_OBJECT_0
        self.kernel.GetOverlappedResult.return_value = False
        with patch('ctypes.get_last_error', side_effect=[ERROR_IO_PENDING, ERROR_DEVICE_NOT_CONNECTED], create=True):
            with self.assertRaises(Disconnected) as failed:
                self.handle.control_transfer(0xc0, 51, 0, 0, 2)
        self.assertEqual(failed.exception.native_error, ERROR_DEVICE_NOT_CONNECTED)
        self.kernel.CancelIoEx.assert_not_called()
        self.kernel.CloseHandle.assert_called_once_with(123)


if __name__ == '__main__':
    unittest.main()
