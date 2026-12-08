from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from gd13my_display import (CONFIG, CONTROL, DISPC, GFX_ATTRIBUTES, GFX_BA0, GFX_DESTINATION_KEY,
                            GFX_PIXEL_INC, GFX_ROW_INC, GFX_SIZE, LcdDisplay, RGB565, TRANS_COLOR, VID1_REGISTERS,
                            uyvy_rgb_software)
from gd13my_block_clock import install_block_clock
from gd13my_bluetooth import VirtualParrot
from gd13my_camera import CameraIsp
from gd13my_gnss import GnssFix, VehiclePulseInput, VirtualGnb, VirtualGnss, nmea
from gd13my_dmb_tuner import IncDmbTuner
from gd13my_mmio import (ClockManager, DebugUart, EmptyI2c, EmptyMcSpi, GpTimer, MicomCdp, OmapIntc, OmapSdMa, OmapUart, QuartUart,
                         I2cBus, PowerRegisters, ReadOnlyHsMmc, SdMaIrq, SyncTimer, TouchController, boot_devices)
from gd13my_musb import HostMusb, UsbTransferError, UsbTransferPending
from gd13my_radio import VirtualRadio
from gd13my_rtc import EpsonRtc


class MusbTransport:
    control_packet_size = 64

    def __init__(self):
        self.requests = []
        self.writes = []

    def reset(self):
        self.requests.clear()

    def control(self, setup, payload):
        self.requests.append((setup, payload))
        return bytes(range(setup[4])) if setup[0] & 0x80 else b''

    def write(self, address, data):
        self.writes.append((address, data))

    def read(self, address, size):
        if address != 0x81:
            raise UsbTransferError('Endpoint fault')
        return b'bulk'


class HostMusbTests(unittest.TestCase):
    def setUp(self):
        self.transport = MusbTransport()
        self.musb = HostMusb(self.transport)

    def fifo_write(self, fifo, data):
        for byte in data:
            self.musb.write(fifo, 1, byte)

    def fifo_read(self, fifo, size):
        return bytes(self.musb.read(fifo, 1) for _ in range(size))

    def test_debug_uart_keeps_bounded_aa_diagnostics_after_serial_trace_cap(self):
        uart = DebugUart(trace_limit=8, diagnostic_limit=128)
        payload = b'noise-noise\r\nI30_AA_DIAG event=after_cap\r\n'
        for byte in payload:
            uart.write(0, 1, byte)

        self.assertEqual(bytes(uart.output), payload[:8])
        self.assertEqual(uart.total_bytes, len(payload))
        self.assertEqual(uart.truncated_bytes, len(payload) - 8)
        self.assertEqual(uart.drain_diagnostics(), b'I30_AA_DIAG event=after_cap\r\n')
        self.assertFalse(uart.drain_diagnostics())

    def test_debug_uart_reports_diagnostic_buffer_overflow(self):
        uart = DebugUart(trace_limit=8, diagnostic_limit=20)
        line = b'I30_AA_DIAG event=diagnostic_buffer_overflow\r\n'
        for byte in line:
            uart.write(0, 1, byte)

        self.assertFalse(uart.drain_diagnostics())
        self.assertEqual(uart.diagnostic_dropped_bytes, len(line))

    def test_connect_interrupt_and_control_in_packets_reach_the_guest(self):
        musb = self.musb
        devices = boot_devices(DebugUart(), timer_irq=True, musb=musb)
        self.assertIs(devices[0x48200000][1].sources[92], musb)
        musb.write(0x0b, 1, 0x30)
        musb.write(0x06, 2, 1)
        musb.set_cable(True, True)
        self.assertFalse(musb.irq_pending())
        self.assertEqual(musb.read(0x60, 1), 0)
        musb.write(0x60, 1, 1)
        self.assertTrue(musb.irq_pending())
        self.assertEqual(musb.read(0x0a, 1), 0x10)
        self.assertFalse(musb.irq_pending())
        self.assertEqual(musb.read(0x60, 1), 0x1d)
        self.fifo_write(0x20, struct.pack('<BBHHH', 0x80, 6, 0x200, 0, 90))
        musb.write(0x102, 2, 0x0a)
        self.assertEqual(musb.read(2, 2), 1)
        self.assertEqual(self.transport.requests, [((0x80, 6, 0x200, 0, 90), b'')])
        for start, count in ((0, 64), (64, 26)):
            musb.write(0x12, 2, 0x20)
            self.assertEqual(musb.read(0x108, 1), count)
            self.assertEqual(self.fifo_read(0x20, count), bytes(range(start, start + count)))
            musb.write(0x102, 2, 0)
        musb.write(0x102, 2, 0x42)
        self.assertIsNone(musb.setup)
        musb.set_cable(False)
        self.assertEqual(musb.read(0x0a, 1), 0x20)
        self.assertEqual(musb.read(0x60, 1), 0x1d)

    def test_vendor_data_out_and_bulk_use_the_selected_endpoint(self):
        musb = self.musb
        musb.set_cable(True)
        self.fifo_write(0x20, struct.pack('<BBHHH', 0x40, 52, 0, 0, 4))
        musb.write(0x102, 2, 0x0a)
        self.assertFalse(self.transport.requests)
        self.fifo_write(0x20, b'i30\0')
        musb.write(0x102, 2, 2)
        self.assertEqual(self.transport.requests, [((0x40, 52, 0, 0, 4), b'i30\0')])
        musb.write(0x11a, 1, 0x21)
        self.fifo_write(0x24, b'aa')
        musb.write(0x112, 2, 1)
        self.assertEqual(self.transport.writes, [(1, b'aa')])
        musb.write(0x114, 2, 64)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x116, 2, 0x20)
        self.assertEqual(musb.read(0x118, 2), 4)
        self.assertEqual(self.fifo_read(0x24, 4), b'bulk')
        musb.write(0x11c, 1, 0x22)
        musb.write(0x116, 2, 0x20)
        self.assertEqual(musb.read(0x116, 2), 4)

    def test_bulk_in_can_nak_before_completing_or_be_cancelled(self):
        musb = self.musb
        musb.set_cable(True)
        musb.write(0x114, 2, 64)
        musb.write(0x11c, 1, 0x21)
        attempts = iter((None, None, b'bulk', None))

        def read(address, size):
            self.assertEqual((address, size), (0x81, 64))
            data = next(attempts)
            if data is None:
                raise UsbTransferPending
            return data

        self.transport.read = read
        musb.write(0x116, 2, 0x20)
        self.assertEqual(musb.read(0x116, 2), 0x20)
        self.assertEqual(musb.read(4, 2), 0)
        self.assertFalse(musb.retry_bulk_reads())
        self.assertTrue(musb.retry_bulk_reads())
        self.assertEqual(musb.read(4, 2), 2)
        self.assertEqual(musb.read(0x116, 2), 1)
        self.assertEqual(self.fifo_read(0x24, 4), b'bulk')

        musb.write(0x116, 2, 0x20)
        musb.write(0x116, 2, 0x10)  # FLUSHFIFO cancels the pending request.
        self.assertFalse(musb.retry_bulk_reads())
        self.assertEqual(musb.read(4, 2), 0)

    def test_disconnect_reports_error_to_pending_bulk_reader(self):
        musb = self.musb
        musb.write(0x60, 1, 1)
        musb.set_cable(True)
        musb.read(10, 1)
        def pending_read(_address, _size):
            raise UsbTransferPending

        self.transport.read = pending_read
        musb.write(0x114, 2, 512)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x116, 2, 0x20)

        musb.set_cable(False)

        self.assertEqual(musb.read(0x116, 2), 4)
        self.assertEqual(musb.read(4, 2), 2)
        self.assertEqual(musb.read(10, 1), 0x20)
        self.assertFalse(musb.retry_bulk_reads())
        musb.set_cable(True)
        self.assertEqual(musb.read(0x116, 2), 0)

    def test_disconnect_reports_error_for_unserviced_bulk_completions(self):
        musb = self.musb
        musb.write(0x60, 1, 1)
        musb.set_cable(True)
        musb.read(10, 1)
        musb.write(0x11a, 1, 0x21)
        self.fifo_write(0x24, b'ack')
        musb.write(0x112, 2, 1)
        musb.write(0x114, 2, 64)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x116, 2, 0x20)

        musb.set_cable(False)

        self.assertEqual(musb.read(0x112, 2), 4)
        self.assertEqual(musb.read(0x116, 2), 4)
        self.assertEqual(musb.read(2, 2), 2)
        self.assertEqual(musb.read(4, 2), 2)
        self.assertEqual(musb.read(10, 1), 0x20)

    def test_disconnect_reports_error_for_unserviced_tx_dma_completion(self):
        musb = self.musb
        musb.dma_memory = (lambda _address, _count: True,
                           lambda _address, count: b'x' * count,
                           lambda _address, _data: None)
        musb.set_cable(True)
        musb.write(0x110, 2, 64)
        musb.write(0x208, 4, 0)
        musb.write(0x20c, 4, 4)
        musb.write(0x204, 2, 0x1b)
        self.assertTrue(musb.dma_irq_pending())

        musb.set_cable(False)

        self.assertTrue(musb.dma_irq_pending())
        self.assertEqual(musb.read(0x204, 2) & 0x101, 0x100)
        self.assertEqual(musb.read(0x200, 1), 1)
        self.assertFalse(musb.dma_irq_pending())

    def test_bulk_mode_zero_dma_feeds_the_fifo_and_latches_a_separate_interrupt(self):
        musb = self.musb
        memory = bytearray(b'abcdefgh........')
        musb.dma_memory = (lambda addr, count: 0 <= addr <= len(memory) - count,
                           lambda addr, count: memory[addr:addr + count],
                           lambda addr, data: memory.__setitem__(slice(addr, addr + len(data)), data))
        devices = boot_devices(DebugUart(), timer_irq=True, musb=musb)
        dma_irq = devices[0x48200000][1].sources[93]
        musb.set_cable(True)
        musb.write(0x110, 2, 64)
        musb.write(0x11a, 1, 0x21)
        musb.write(0x208, 4, 0)
        musb.write(0x20c, 4, 8)
        musb.write(0x204, 4, 0x61b)
        self.assertEqual(musb.read(0x208, 4), 8)
        self.assertEqual(musb.read(0x20c, 4), 0)
        self.assertEqual(musb.read(0x112, 2) & 3, 2)
        self.assertEqual(self.transport.writes, [])
        self.assertTrue(dma_irq.irq_pending())
        self.assertEqual(musb.read(0x200, 4), 1)
        self.assertFalse(dma_irq.irq_pending())
        musb.write(0x112, 2, 1)
        self.assertEqual(self.transport.writes, [(1, b'abcdefgh')])

        musb.write(0x114, 2, 64)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x218, 4, 8)
        musb.write(0x21c, 4, 8)
        musb.write(0x214, 4, 0x619)
        self.assertFalse(dma_irq.irq_pending())
        musb.write(0x116, 2, 0x8020)
        self.assertEqual(memory[8:], b'bulk....')
        self.assertEqual(musb.read(0x218, 4), 12)
        self.assertEqual(musb.read(0x21c, 4), 4)
        self.assertEqual(musb.read(0x116, 2) & 1, 1)
        self.assertEqual(musb.read(0x118, 2), 0)
        self.assertEqual(musb.endpoints[1].short_dma_count, 4)
        musb.write(0x116, 2, 0x8000)  # Software acknowledges the drained short packet.
        self.assertEqual(musb.read(0x116, 2) & 1, 0)
        self.assertEqual(musb.read(0x200, 1), 2)

    @unittest.skipUnless(importlib.util.find_spec('unicorn'), 'Requires Unicorn')
    def test_stock_hcd_retires_only_a_matching_short_bulk_dma(self):
        from unicorn import UC_ARCH_ARM, UC_MODE_ARM, Uc
        from gd13my_arm import RM
        from gd13my_hcd_compat import DMA_RX_DONE, DMA_RX_MORE, install_short_bulk_in

        musb = self.musb
        musb.set_cable(True, high_speed=True)
        musb.write(0x11c, 1, 0x21)
        endpoint = musb.endpoints[1]
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(DMA_RX_MORE & ~0xfff, 0x1000)
        cpu.mem_map(0x1000, 0x1000)
        # .061's transfer-size check and request-more flag.
        words = (0xe1530002, 0x2a000002, 0xe3510000, 0x13a03001, 0x15893000)
        cpu.mem_write(DMA_RX_MORE - 4, struct.pack('<5I', *words))
        install_short_bulk_in(cpu, musb)

        for reported, expected in ((74, 0), (0, 1)):
            with self.subTest(reported=reported):
                endpoint.short_dma_count = reported
                cpu.mem_write(0x1000, bytes(4))
                for index, value in {1: 74, 2: 512, 3: 74, 5: 1, 9: 0x1000, 10: 10}.items():
                    cpu.reg_write(RM[index], value)
                with patch('gd13my_hcd_compat.instruction',
                           side_effect=lambda _, address: int.from_bytes(cpu.mem_read(address, 4), 'little')):
                    cpu.emu_start(DMA_RX_MORE - 4, DMA_RX_DONE)
                self.assertEqual(int.from_bytes(cpu.mem_read(0x1000, 4), 'little'), expected)
                self.assertEqual(endpoint.short_dma_count, 0)

    def test_zero_length_bulk_receive_completes_dma_without_touching_ram(self):
        musb = self.musb
        self.transport.read = lambda _address, _size: b''
        def unexpected_memory_access(*_):
            self.fail('An empty USB packet must not access DMA memory')
        musb.dma_memory = (unexpected_memory_access,) * 3
        musb.set_cable(True, high_speed=True)
        musb.write(0x114, 2, 512)
        musb.write(0x11c, 1, 0x21)
        musb.write(0x116, 2, 0xc020)
        self.assertEqual(musb.read(0x118, 2), 0)
        self.assertEqual(musb.read(0x116, 2), 0x8001)
        musb.write(0x208, 4, 0x81787000)
        musb.write(0x20c, 4, 0)
        musb.write(0x204, 4, 0x619)
        self.assertEqual(musb.read(0x204, 4), 0x618)
        self.assertEqual(musb.read(0x208, 4), 0x81787000)
        self.assertEqual(musb.read(0x116, 2), 0x8001)
        self.assertEqual(musb.read(0x200, 1), 1)


class Gd13myPeripheralTests(unittest.TestCase):
    def test_gnb_replies_after_stock_reset_and_receiver_enable(self):
        gnb = VirtualGnb()
        uart = OmapUart()
        gpio = boot_devices(DebugUart(), uart2=uart, gnb=gnb)[0x48310000][1]
        uart.write(4, 1, 1)
        gpio.write(0x94, 4, gnb.RESET_PIN)
        gnb.service(uart, 0, 1000)
        self.assertEqual(gnb.state, 'reset asserted')
        gpio.write(0x90, 4, gnb.RESET_PIN)
        gnb.service(uart, 100, 1000)
        gnb.service(uart, 219, 1000)
        self.assertFalse(uart.irq_pending())
        gnb.service(uart, 220, 1000)
        self.assertTrue(uart.irq_pending())
        gnb.update(uart, True, GnssFix(speed=72))
        message = bytes(uart.read(0, 1) for _ in gnb.STARTUP)
        self.assertEqual(message, b'#STAT 0 506 &67\r\n')
        self.assertEqual(sum(message[1:message.index(b'&')]) & 255, int(message[-4:-2], 16))
        gnb.service(uart, 1220, 1000)
        self.assertEqual(gnb.transmitted, 1)

    def test_virtual_radio_reports_stock_tuning_indexes_and_keeps_band_settings(self):
        radio = VirtualRadio()
        self.assertEqual(radio.receive(bytes.fromhex('81 02 49 81'))[:6], bytes.fromhex('81 10 59 81 46 10'))
        self.assertEqual(radio.receive(bytes.fromhex('81 02 24 00'))[4], 71)
        self.assertEqual(radio.receive(bytes.fromhex('81 01 27'))[4], 136)
        self.assertEqual(radio.report()['virtual_signal'], 100)
        self.assertEqual(radio.receive(bytes.fromhex('71 01 01'))[4], 52)
        self.assertEqual(radio.report()['frequency_khz'], 999)
        self.assertEqual(radio.receive(bytes.fromhex('81 02 49 81'))[4], 136)
        self.assertEqual(radio.report()['band'], 'AM')
        self.assertIsNone(radio.receive(bytes.fromhex('81 02 49')))
        self.assertIsNone(radio.receive(bytes.fromhex('ff 00')))

    def test_virtual_radio_monitor_follows_the_micom_source_and_tuned_station(self):
        radio = VirtualRadio()
        micom = MicomCdp(OmapUart(), radio=radio)
        radio.monitor = True
        self.assertIsNone(radio.monitored_station)
        micom.panel_source('radio', True)
        micom.panel_source('radio', False)
        station = radio.monitored_station
        first = radio.audio_block(station, 0.0)
        self.assertEqual(len(first), 3840)
        self.assertTrue(any(first))
        self.assertIsNone(radio.audio_block(station, 0.01))
        self.assertEqual(radio.audio_block(station, 0.03), first)
        radio.tune(1)
        self.assertIsNone(radio.audio_block(radio.monitored_station, 0.05))
        radio.tune(1, seek=True)
        self.assertNotEqual(radio.audio_block(radio.monitored_station, 0.06), first)
        micom.panel_source('dmb', True)
        micom.panel_source('dmb', False)
        self.assertIsNone(radio.audio_block(radio.monitored_station, 0.10))

    def test_gps1_vehicle_pulses_raise_gpio2_irq_and_preserve_reverse_input(self):
        sensors = VehiclePulseInput(3600)
        board = boot_devices(DebugUart(), timer_irq=True, vehicle_sensors=sensors)
        gpio2, gpio3 = (board[base][1] for base in (0x49050000, 0x49052000))
        gpio2.write(0x48, 4, sensors.SPEED_PIN)
        gpio2.write(0x64, 4, sensors.SPEED_PIN)
        sensors.service(0, 1000, 10)
        sensors.service(99, 1000, 10)
        self.assertFalse(gpio2.irq_pending())
        sensors.service(100, 1000, 10)
        self.assertTrue(gpio2.irq_pending())
        sensors.service(200, 1000, 10)
        self.assertEqual((sensors.emitted, sensors.missed), (1, 1))
        gpio2.write(0x18, 4, sensors.SPEED_PIN)
        gpio2.write(0x18, 4, sensors.SPEED_PIN)
        self.assertEqual(sensors.report()['acknowledged'], 1)
        sensors.service(300, 1000, 10)
        self.assertEqual(sensors.emitted, 2)
        sensors.set_reverse(True)
        self.assertEqual(gpio3.read(0x38, 4), sensors.REVERSE_PIN)

    def test_camera_dma_commits_pixels_before_irq_and_stops_on_signal_loss(self):
        camera = CameraIsp(now=lambda: 0)
        start = 0x80001000
        width, height, pitch = 720, 480, 1440
        memory = {}
        def write(address, pixels):
            self.assertFalse(camera.irq_pending())
            memory[address] = pixels
        for offset, value in ((camera.CTRL, camera.CCDC_CLOCK), (camera.PCR, 1),
                              (camera.SYN_MODE, camera.CAPTURE_WRITE), (camera.IRQ_ENABLE, camera.FRAME_IRQ),
                              (camera.HORZ_INFO, width * 2 - 1), (camera.VERT_LINES, height - 1),
                              (camera.STRIDE, pitch), (camera.ADDRESS, start)):
            camera.write(offset, 4, value)
        camera.service(lambda address, length: address == start and length == pitch * height, write)
        self.assertEqual(len(memory[start]), pitch * height)
        self.assertEqual(memory[start][:4], b'\x80\x18\x80\x18')
        self.assertTrue(camera.irq_pending())
        camera.write(camera.IRQ_STATUS, 4, camera.FRAME_IRQ)
        self.assertFalse(camera.irq_pending())
        self.assertEqual(camera.completed_irqs, 1)
        camera.decoder.signal = False
        camera.service(lambda *_: True, self.fail)
        self.assertEqual(camera.decoder.read(0x10), 0)
        self.assertEqual(camera.frames, 1)

    def test_quart_word_registers_and_dlab_do_not_alias_uart_fifo_or_interrupt_enable(self):
        quart = QuartUart()
        quart.write(2, 2, 0x100)
        quart.write(6, 1, 0x83)
        quart.write(0, 1, 120)
        quart.write(2, 1, 1)
        self.assertEqual((quart.read(0, 1), quart.read(2, 1), quart.read(2, 2)), (120, 1, 0x100))
        quart.write(6, 1, 0xbf)
        quart.write(4, 1, 0x10)
        quart.write(6, 1, 3)
        quart.write(4, 1, 0x47)
        self.assertEqual(quart.read(4, 1), 0xc1)
        self.assertEqual(quart.read(0x0a, 1), 0x60)
        quart.write(6, 1, 0xbf)
        self.assertEqual(quart.read(4, 1), 0x10)

    def test_virtual_bluetooth_waits_for_gpio_reset_then_routes_fifo_irq(self):
        bt = VirtualParrot()
        board = boot_devices(DebugUart(), timer_irq=True, bluetooth=bt)
        quart, gpio1, gpio3 = (board[addr][1] for addr in (0x18000000, 0x48310000, 0x49052000))
        gpio1.write(0x48, 4, bt.IRQ_PIN)
        gpio1.write(0x64, 4, bt.IRQ_PIN)
        quart.write(2, 1, 1)
        quart.write(4, 1, 0x47)
        bt.service(2000, 1000)
        self.assertFalse(gpio1.irq_pending())
        gpio3.write(0x90, 4, bt.RESET_PIN)
        gpio3.write(0x94, 4, bt.RESET_PIN)
        bt.service(2000, 1000)
        bt.service(2249, 1000)
        self.assertFalse(gpio1.irq_pending())
        bt.service(2250, 1000)
        self.assertTrue(gpio1.irq_pending())
        self.assertEqual(quart.read(4, 1), 0xcc)
        self.assertEqual(bytes(quart.read(0, 1) for _ in bt.STARTUP), bt.STARTUP)
        gpio1.write(0x18, 4, bt.IRQ_PIN)
        self.assertFalse(gpio1.irq_pending())
        for byte in b'AT\r':
            quart.write(0, 1, byte)
        self.assertEqual(bytes(quart.read(0, 1) for _ in range(6)), b'\r\nOK\r\n')
        for byte in b'AT*PFAKE=1234\r':
            quart.write(0, 1, byte)
        self.assertFalse(quart.rx)
        self.assertEqual(bt.status()['at_commands'], {'AT': 1, '*PFAKE': 1})
        for byte in b'AT*PALGONR=21,0,10\r':
            quart.write(0, 1, byte)
        self.assertEqual(bytes(quart.read(0, 1) for _ in range(6)), b'\r\nOK\r\n')
        self.assertEqual(bt.status()['configured_audio_options'], 1)
        for byte in b'AT*PALGONR=21,0\r':
            quart.write(0, 1, byte)
        self.assertEqual(bytes(quart.read(0, 1) for _ in range(9)), b'\r\nERROR\r\n')
        self.assertEqual(bt.audio_options[b'*PALGONR'], (21, 0, 10))
        for byte in b'AT*POFF\r':
            quart.write(0, 1, byte)
        self.assertEqual(bytes(quart.read(0, 1) for _ in range(13)), b'\r\n*POFF:END\r\n')
        self.assertEqual(bt.state, 'powered off')
        bt.configure(False)
        self.assertEqual(quart.read(0x0c, 1), 0)
        self.assertEqual(bt.state, 'disconnected')

    def test_micom_delivers_validated_startup_frames_through_uart(self):
        uart = OmapUart()
        micom = MicomCdp(uart)
        uart.peer = micom.receive
        uart.write(4, 1, 3)
        self.assertEqual(uart.read(8, 1), 2)
        self.assertFalse(uart.irq_pending())
        for byte in bytes.fromhex('16 00 e0 01 03 00'):
            uart.write(0, 1, byte)
        self.assertEqual(uart.read(0x14, 1), 0x60)
        for byte in bytes.fromhex('16 00 e0 01 03 e2'):
            uart.write(0, 1, byte)
        self.assertEqual(uart.read(8, 1), 4)
        data = bytearray()
        while uart.read(0x14, 1) & 1:
            data.append(uart.read(0, 1))
        self.assertEqual(data, bytes.fromhex('16 00 06 06 16 00 e0 02 12 00 f0 16 01 e0 01 13 f3'))
        self.assertEqual(list(micom.exchanges), ['e0 01 03'])

    def test_micom_reports_native_audio_options_and_counts_guest_beep(self):
        uart = OmapUart()
        micom = MicomCdp(uart)
        effects = []
        micom.beep_trigger = effects.append
        for value in bytes.fromhex('16 00 d0 01 49 98'):
            micom.receive(value)
        data = bytes(uart.input)
        self.assertEqual(data[4:-1], bytes.fromhex('16 00 d0 0d 59 0f 01 0a 0a 0a 00 ff ff ff 01 01 00'))
        self.assertEqual(len(data), 22)
        for value in bytes.fromhex('16 02 d0 02 e1 01 30'):
            micom.receive(value)
        self.assertEqual(micom.beep_requests, 1)
        for value in bytes.fromhex('16 03 d0 02 e1 82 b2 16 04 d0 02 e1 03 34'):
            micom.receive(value)
        self.assertEqual(micom.beep_commands, {'01': 1, '82': 1})
        self.assertEqual(effects, [2, 3])
        micom.set_beep_enabled(False)
        self.assertFalse(micom.beep_enabled)
        self.assertEqual(bytes(uart.input)[-7:-1], bytes.fromhex('16 01 d0 02 ba 00'))
        micom.audio_request(0xe1, (2,))
        self.assertEqual(effects, [2, 3])
        self.assertFalse(micom.media_muted)

    def test_micom_source_changes_preserve_separate_audio_settings(self):
        uart = OmapUart()
        micom = MicomCdp(uart)
        micom.set_navigation_volume(6)
        micom.audio_request(0xa1, (27, 1))
        micom.audio_request(0xa5, (9, 11, 1))
        micom.audio_request(0xa6, (7, 10, 13, 1))
        micom.audio_request(0xa9, (2,))
        micom.audio_request(0xac, (3,))
        micom.set_media_muted(True)
        for source in ('phone', 'radio', 'media', 'dmb'):
            micom.panel_source(source, True)
            micom.panel_source(source, False)
        micom.report_audio_options()
        self.assertEqual(bytes(uart.input)[-16:-1],
                         bytes.fromhex('d0 0d 59 1b 00 0a 09 0b 00 07 0a 0d 03 01 02'))
        self.assertEqual(micom.navigation_volume, 6)
        micom.set_media_muted(False)
        self.assertEqual(bytes(uart.input)[-5:-1], bytes.fromhex('d0 02 b2 01'))

    def test_micom_reports_navigation_knob_level_when_the_guest_requests_it(self):
        uart = OmapUart()
        micom = MicomCdp(uart)
        self.assertEqual(micom.set_navigation_volume(19), 18)
        for byte in bytes.fromhex('16 10 d0 01 c2 03'):
            micom.receive(byte)
        self.assertEqual(bytes(uart.input), bytes.fromhex('16 00 d0 02 d1 12 11 16 10 06 16 16 01 d0 02 d2 12 13'))
        micom.audio_request(0xc1, (0, 3))
        self.assertEqual(micom.navigation_volume, 17)
        micom.audio_request(0xc1, (0, 2))
        self.assertEqual(micom.navigation_volume, 18)
        self.assertEqual(micom.media_volume, 15)

    def test_micom_version_uses_separate_ack_and_fixed_width_data_frames(self):
        uart = OmapUart()
        version = b'GD13_I.K0R.SOP.150226.013'.ljust(32, b'\0')
        micom = MicomCdp(uart, version=version)
        request = bytes.fromhex('16 17 e0 01 82 74')
        for byte in request[:-1] + b'\0':
            micom.receive(byte)
        self.assertFalse(uart.input)
        for byte in request:
            micom.receive(byte)
        expected = bytes.fromhex('16 17 06 11 16 00 e0 21 92') + version + bytes((0x11,))
        self.assertEqual(bytes(uart.input), expected)
        uart.input.clear()
        for byte in request:
            micom.receive(byte)
        self.assertEqual(bytes(uart.input), bytes.fromhex('16 17 06 11'))

    def test_idle_wake_reports_retained_power_domains(self):
        power = PowerRegisters()
        power.wake()
        self.assertEqual([power.read(offset, 4) for offset in (0x9e8, 0xae8)], [3, 3])

    def test_sgx530_revision_is_read_only(self):
        _, sgx = boot_devices(DebugUart())[0x50000000]
        sgx.write(0x14, 4, 0)
        self.assertEqual(sgx.read(0x14, 4), 0x00010201)

    def test_mcspi_channels_shift_on_enabled_tx_and_consume_rx_status(self):
        _, spi = boot_devices(DebugUart())[0x48098000]
        spi.write(0x68, 4, 15 << 7)
        spi.write(0x74, 4, 0x1234)
        self.assertEqual(spi.read(0x6c, 4), 0)
        spi.write(0x70, 4, 1)
        self.assertEqual(spi.read(0x6c, 4), 2)
        spi.write(0x74, 4, 0x1234)
        self.assertEqual(spi.read(0x6c, 4), 7)
        self.assertEqual(spi.read(0x78, 4), 0xffff)
        self.assertEqual(spi.read(0x6c, 4), 6)
        spi.write(0x68, 4, (15 << 7) | (2 << 12))
        spi.write(0x74, 4, 0)
        self.assertEqual(spi.read(0x6c, 4), 6)

    def test_touch_routes_gpio_and_spi_interrupts_and_encodes_both_contact_edges(self):
        touch = TouchController()
        devices = boot_devices(DebugUart(), timer_irq=True, touch=touch)
        _, intc = devices[0x48200000]
        _, spi = devices[0x48098000]
        intc.write(0xa8, 4, 1)
        intc.write(0xc8, 4, 2)
        touch.gpio.write(0x64, 4, touch.PIN)
        touch.gpio.write(0x4c, 4, touch.PIN)
        spi.write(0x68, 4, 31 << 7)
        spi.write(0x70, 4, 1)
        spi.write(0x1c, 4, 1 << 14)
        for down, prefix in ((True, 0xc1000000), (False, 0xc0000000)):
            touch.submit(0x345, 0x156, down)
            self.assertEqual(intc.pending(), [32])
            touch.gpio.write(0x18, 4, touch.PIN)
            spi.write(0x74, 4, 0x80000000)
            self.assertEqual(spi.read(0x78, 4), prefix | 0x314556)
            self.assertEqual(intc.pending(), [65])
            spi.write(0x18, 4, 1 << 14)
            self.assertEqual(intc.pending(), [])

    def test_isp1582_reset_uses_spaced_byte_lanes_and_preserves_chip_id(self):
        _, usb = boot_devices(DebugUart())[0x20000000]
        usb.write(0xf0, 1, 0x5a)
        usb.write(0x1a, 1, 0xff)
        self.assertEqual(usb.read(0x1a, 1), 2)
        usb.write(0x18, 1, 0x10)
        self.assertEqual(usb.read(0xf0, 1), 0x5a)
        usb.write(0x18, 1, 0)
        self.assertEqual(usb.read(0xf0, 1), 0)
        self.assertEqual(usb.read(0x1a, 1), 0)
        usb.write(0xe2, 1, 0xff)
        self.assertEqual([usb.read(offset, 1) for offset in (0xe0, 0xe2, 0xe4)], [0x30, 0x82, 0x15])

    def test_disconnected_musb_keeps_cable_status_read_only(self):
        _, musb = boot_devices(DebugUart())[0x480ab000]
        self.assertEqual(musb.read(0x60, 1), 0x80)
        musb.write(0x60, 1, 0xff)
        self.assertEqual(musb.read(0x60, 1), 0x83)
        musb.write(0x404, 4, 2)
        self.assertEqual(musb.read(0x408, 4), 1)
        self.assertEqual(musb.read(0x60, 1), 0x80)

    def test_musb_flushfifo_clears_on_empty_control_endpoint(self):
        _, musb = boot_devices(DebugUart())[0x480ab000]
        musb.write(0x103, 1, 1)
        self.assertEqual(musb.read(0x103, 1), 0)
        musb.write(0x102, 2, 0x100)
        self.assertEqual(musb.read(0x102, 2), 0)

    def test_iva2_dpll_status_tracks_guest_lock_and_bypass_requests(self):
        clock = ClockManager()
        self.assertEqual(clock.read(0x24, 4), 0)
        clock.write(0x04, 4, 0x47)
        self.assertEqual(clock.read(0x24, 4), 1)
        clock.write(0x24, 4, 0)
        self.assertEqual(clock.read(0x24, 4), 1)
        clock.write(0x04, 4, 0x45)
        self.assertEqual(clock.read(0x24, 4), 0)

    def test_core_interconnect_status_reports_running_clocks(self):
        clock = ClockManager()
        clock.write(0xa48, 4, 0xf)
        self.assertEqual(clock.read(0xa48, 4), 0xf)
        clock.write(0xa4c, 4, 0)
        self.assertEqual(clock.read(0xa4c, 4), 3)

    def test_iva2_peripheral_soft_resets_clear_registers_and_report_reset_done(self):
        devices = boot_devices(DebugUart())
        for base, name in ((0x48094000, 'Mailbox'), (0x5d000000, 'IVA2 MMU')):
            with self.subTest(name=name):
                device_name, bank = devices[base]
                self.assertEqual(device_name, name)
                bank.write(0x1c, 4, 1)
                bank.write(0x10, 4, 2)
                self.assertEqual(bank.read(0x10, 4), 0)
                self.assertEqual(bank.read(0x14, 4), 1)
                self.assertEqual(bank.read(0x1c, 4), 0)

    def test_native_emmc_fifo_matches_arm_sector_reads(self):
        from unicorn import UC_ARCH_ARM, UC_MODE_ARM, Uc
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3

        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        clock = install_block_clock(cpu, lambda *_: None)
        if clock is None or not hasattr(clock.library, 'gd13my_mmc_read'):
            self.skipTest('Native GD13MY MMC helper is unavailable')
        cpu.mem_map(0x1000, 0x1000)
        cpu.mem_write(0x1000, struct.pack('<4I', 0xe5902000, 0xe4812004, 0xe2533001, 0x1afffffb))
        with tempfile.TemporaryFile() as image:
            expected = bytes(index % 251 for index in range(1024))
            image.write(expected)
            image.flush()
            mmc = ReadOnlyHsMmc(image)
            mmc.attach_fifo(clock.map_mmc(cpu, 0x4809c000, 4096,
                                           lambda _, offset, size, bank: bank.read(offset, size),
                                           lambda _, offset, size, value, bank: bank.write(offset, size, value), mmc))
            mmc.payload = expected
            cpu.reg_write(UC_ARM_REG_R0, 0x4809c120)
            cpu.reg_write(UC_ARM_REG_R1, 0x1200)
            for status in (mmc.BRR, mmc.TC):
                cpu.reg_write(UC_ARM_REG_R3, 128)
                cpu.emu_start(0x1000, 0x1010, count=1024)
                self.assertEqual(mmc.read(0x130, 4), status)
                mmc.write(0x130, 4, status)
            self.assertEqual(bytes(cpu.mem_read(0x1200, 1024)), expected)
            self.assertEqual(mmc.payload, b'')
            self.assertEqual(mmc.bytes_read, len(expected))
            self.assertEqual(mmc.fifo.words_read, 254)

    def test_emmc_reads_a_sector_and_refuses_writes(self):
        sector = bytes(range(256)) * 2
        with tempfile.TemporaryFile() as image:
            image.write(bytes(512) + sector)
            image.flush()
            mmc = ReadOnlyHsMmc(image, first_lba=131070)
            mmc.write(0x10c, 4, 1 << 24)
            self.assertEqual(mmc.read(0x110, 4), 0xc0ff8000)
            mmc.write(0x108, 4, 1 << 16)
            mmc.write(0x10c, 4, 3 << 24)
            mmc.write(0x10c, 4, 7 << 24)
            mmc.write(0x130, 4, 0xffffffff)
            mmc.write(0x104, 4, 512)
            mmc.write(0x108, 4, 131071)
            mmc.write(0x10c, 4, (17 << 24) | (1 << 21))
            self.assertTrue(mmc.read(0x130, 4) & mmc.BRR)
            data = b''.join(struct.pack('<I', mmc.read(0x120, 4)) for _ in range(128))
            self.assertEqual(data, sector)
            self.assertEqual(list(mmc.read_requests), [(131071, 1)])
            self.assertTrue(mmc.read(0x130, 4) & mmc.TC)
            mmc.write(0x10c, 4, 24 << 24)
            self.assertTrue(mmc.read(0x110, 4) & (1 << 26))
            image.seek(512)
            self.assertEqual(image.read(), sector)

    def test_emmc_accepts_the_multiblock_read_used_by_nav_map_init(self):
        count = 0x1ff8
        marker = b'last map sector'.ljust(512, b'\0')
        with tempfile.TemporaryFile() as image:
            image.seek((count - 1) * 512)
            image.write(marker)
            image.flush()
            mmc = ReadOnlyHsMmc(image, first_lba=131070)
            mmc.write(0x10c, 4, 1 << 24)
            mmc.write(0x108, 4, 1 << 16)
            mmc.write(0x10c, 4, 3 << 24)
            mmc.write(0x10c, 4, 7 << 24)
            mmc.write(0x130, 4, 0xffffffff)
            mmc.write(0x104, 4, count << 16 | 512)
            mmc.write(0x108, 4, 131070)
            mmc.write(0x10c, 4, 0x12220032)
            self.assertEqual(list(mmc.read_requests), [(131070, count)])
            self.assertFalse(mmc.read(0x130, 4) & (mmc.DTO | mmc.ERRI))
            self.assertEqual(mmc.read_data((count - 1) * 512), bytes((count - 1) * 512))
            self.assertEqual(mmc.read_data(512), marker)
            self.assertTrue(mmc.read(0x130, 4) & mmc.TC)

    def test_dispc_captures_latched_rgb565_pixels_with_row_padding(self):
        display = LcdDisplay()
        base = 0x80001000
        ram = struct.pack('<5H', 0xf800, 0x07e0, 0xabcd, 0x001f, 0xffff)
        for reg, value in ((GFX_BA0, base), (GFX_SIZE, 0x00010001), (GFX_ATTRIBUTES, 0x0d),
                           (GFX_ROW_INC, 3), (GFX_PIXEL_INC, 1), (CONTROL, 0x21)):
            display.write(DISPC + reg, 4, value)
        display.write(DISPC + GFX_BA0, 4, 0x90000000)  # Shadow update, no GO yet.
        report, image = display.capture(lambda _, n: ram[:n], lambda addr, n: addr == base and n == len(ram))
        self.assertEqual((report['width'], report['height'], report['uniform']), (2, 2, False))
        length = struct.unpack_from('>I', image, 33)[0]
        self.assertEqual(image[37:41], b'IDAT')
        self.assertEqual(zlib.decompress(image[41:41 + length]), bytes.fromhex('00 ff0000 00ff00 00 0000ff ffffff'))
        _, raw = display.capture_rgb(lambda _, n: ram[:n], lambda addr, n: addr == base and n == len(ram))
        self.assertEqual(raw, b'P6\n2 2\n255\n' + bytes.fromhex('ff0000 00ff00 0000ff ffffff'))

    def test_emmc_sd_dma_and_settings_overlay(self):
        data = bytes(range(256)) * 2
        with tempfile.TemporaryFile() as image:
            image.write(data + bytes(512))
            image.flush()
            card = ReadOnlyHsMmc(image, writable_lbas=(1, 2))
            seed = b'S' * 512
            card.initial_sectors[1] = seed
            card.write(0x10c, 4, 7 << 24)
            card.write(0x104, 4, 512)
            memory = {}
            port, target = 0x4809c120, 0x83000000
            dma = OmapSdMa(card, port, (lambda a, n: (a, n) == (target, 512), memory.get, memory.__setitem__))
            irq = SdMaIrq(dma, 0)
            for offset, value in ((0x18, 1), (0x88, 1 << 5), (0x90, 2), (0x94, 128), (0x98, 1),
                                  (0x9c, port), (0xa0, target), (0x80, (1 << 14) | (1 << 7))):
                dma.write(offset, 4, value)
            card.write(0x10c, 4, (17 << 24) | (1 << 21) | 1)
            dma.service()
            self.assertEqual(memory[target], data)
            self.assertTrue(irq.irq_pending())
            self.assertTrue(card.read(0x130, 4) & card.TC)
            dma.write(8, 4, 1)
            self.assertFalse(irq.irq_pending())
            card.write(0x108, 4, 1)
            card.write(0x10c, 4, (17 << 24) | (1 << 21))
            self.assertEqual(card.read_data(512), seed)
            self.assertFalse(card.overlay)
            card.write(0x10c, 4, (24 << 24) | (1 << 21))
            for (word,) in struct.iter_unpack('<I', data):
                card.write(0x120, 4, word)
            card.write(0x10c, 4, (17 << 24) | (1 << 21))
            self.assertEqual(card.read_data(512), data)
            image.seek(512)
            self.assertEqual(image.read(), bytes(512))

    def test_mcbsp_playback_dma_half_frame_link_and_stop(self):
        source = 0x81770000
        data = bytes(range(80))
        dma = OmapSdMa(None, 0, (lambda start, size: source <= start <= source + 80 - size,
                                  lambda start, size: data[start - source:start - source + size], None))
        dma.playback_clock = (44100, 44100)
        chunks = []
        dma.playback_sink = lambda port, chunk: chunks.append((port, chunk))
        first, following = dma.CHANNEL, dma.CHANNEL + dma.STRIDE
        dma.write(0x18, 4, 3)
        for base, address, link in ((first, source, 1), (following, source + 40, 0)):
            for offset, value in ((4, dma.LINK_ENABLE | link), (8, 0x0e), (0x10, 2), (0x14, 10),
                                  (0x18, 1), (0x1c, address), (0x20, dma.MCBSP_TX), (0, 0x0400105f)):
                dma.write(base + offset, 4, value)
        dma.write(first, 4, dma.read(first, 4) | dma.ENABLE)
        dma.service_playback(100)
        dma.service_playback(104)
        self.assertFalse(SdMaIrq(dma, 0).irq_pending())
        dma.service_playback(105)
        self.assertEqual(chunks, [(dma.MCBSP_TX, data[:20])])
        dma.write(first + 0x1c, 4, source + 40)  # The active transfer retains its latched source.
        self.assertEqual(dma.read(first + 0x0c, 4), 4)
        self.assertTrue(SdMaIrq(dma, 0).irq_pending())
        dma.write(0x08, 4, 1)
        dma.service_playback(110)
        self.assertEqual(chunks, [(dma.MCBSP_TX, data[:20]), (dma.MCBSP_TX, data[20:40])])
        self.assertEqual(dma.playback_transfers, 1)
        self.assertFalse(dma.read(first, 4) & dma.ENABLE)
        self.assertTrue(dma.read(following, 4) & dma.ENABLE)
        dma.write(following, 4, dma.read(following, 4) & ~dma.ENABLE)
        dma.service_playback(200)
        self.assertFalse(dma.playback)
        self.assertEqual(dma.playback_transfers, 1)

    def test_dmb_spi_ping_pong_latches_irq_after_each_complete_guest_buffer(self):
        destination = 0x81770000
        first_packet = b'\x47' + bytes(187)
        last_packet = b'\x47' + b'\x01' * 187
        tuner = IncDmbTuner(transport=first_packet * 8 + last_packet)
        writes = []
        dma = OmapSdMa(None, 0, (lambda address, size: destination <= address <= destination + 8192 - size,
                                 None, lambda address, data: writes.append((address, data))))
        spi = EmptyMcSpi()
        dma.dmb_source = spi, tuner
        first, second = dma.CHANNEL, dma.CHANNEL + dma.STRIDE
        dma.write(0x18, 4, 3)
        for base, address, link in ((first, destination, 1), (second, destination + 1504, 0)):
            for offset, value in ((4, dma.LINK_ENABLE | link), (8, 0x20), (0x10, 0x200000), (0x14, 4),
                                  (0x18, 376), (0x1c, dma.MCSPI3_RX0), (0x20, address), (0, 0x05007050)):
                dma.write(base + offset, 4, value)
        dma.write(first, 4, dma.read(first, 4) | dma.ENABLE)
        spi.write(0x2c, 4, 0x79fd0)
        spi.write(0x34, 4, 1)
        for offset, byte in enumerate(tuner.RF_TEST_CHANNEL, tuner.RF_TUNING.start):
            tuner.write(2 * offset + 1, byte)
        tuner.write(2 * 0x53a + 1, 1)
        dma.service_dmb()
        self.assertEqual(writes, [])
        tuner.service(100, 1000)
        dma.service_dmb()
        self.assertTrue(tuner.streaming)
        self.assertEqual(writes, [(destination, first_packet * 8)])
        self.assertTrue(SdMaIrq(dma, 0).irq_pending())
        self.assertTrue(dma.read(second, 4) & dma.ENABLE)
        dma.write(0x08, 4, 1)
        dma.service_dmb()
        self.assertFalse(SdMaIrq(dma, 0).irq_pending())
        tuner.service(150, 1000)
        dma.service_dmb()
        self.assertEqual(writes[1], (destination + 1504, last_packet + tuner.NULL_PACKET * 7))
        self.assertEqual(dma.dmb_transfers, 2)
        spi.write(0x34, 4, 0)
        tuner.service(210, 1000)
        dma.service_dmb()
        self.assertEqual(dma.dmb_transfers, 2)
        tuner.write(2 * 0x53a + 1, 1)
        tuner.service(310, 1000)
        self.assertTrue(tuner.locked)
        self.assertFalse(tuner.streaming)

    def test_guidance_and_media_mcbsp_finish_and_present_independent_pcm(self):
        source = 0x81770000
        dma = OmapSdMa(None, 0, (lambda start, size: source <= start and start + size <= source + 16,
                                 lambda start, size: bytes([1 + (start - source) // 8]) * size, None))
        dma.playback_clock = (44100, 44100)
        events = []
        dma.playback_sink = lambda endpoint, pcm: events.append((endpoint, pcm))
        for index, endpoint in enumerate((dma.MCBSP_TX, dma.MCBSP_GUIDANCE)):
            channel = dma.CHANNEL + dma.STRIDE * index
            for offset, value in ((0x10, 2), (0x14, 2), (0x18, 1), (0x1c, source + index * 8),
                                  (0x20, endpoint), (0, 0x0400105f | dma.ENABLE)):
                dma.write(channel + offset, 4, value)
        dma.service_playback(100)
        dma.service_playback(102)
        self.assertEqual(dma.playback_transfers, 2)
        self.assertEqual(events, [(dma.MCBSP_TX, b'\x01' * 4)] * 2 + [(dma.MCBSP_GUIDANCE, b'\x02' * 4)] * 2)

    def test_dispc_preserves_stock_controls_over_video_at_the_graphics_key(self):
        display = LcdDisplay()
        base = 0x84000000
        key = 0xf818
        memory = bytearray(struct.pack('<HHI', 0xf800, key, 0))
        for register, value in zip(VID1_REGISTERS, (base + 4, 0, 1, 0x0d, 1, 1)):
            display.write(DISPC + register, 4, value)
        for register, value in ((GFX_BA0, base), (GFX_SIZE, 1), (GFX_ATTRIBUTES, 0x0d), (GFX_ROW_INC, 1),
                                (GFX_PIXEL_INC, 1), (CONFIG, GFX_DESTINATION_KEY), (TRANS_COLOR, key), (CONTROL, 0x21)):
            display.write(DISPC + register, 4, value)

        def contains(address, size):
            return base <= address and address + size <= base + len(memory)

        def write(address, data):
            offset = address - base
            memory[offset:offset + len(data)] = data

        def read(address, size):
            offset = address - base
            return memory[offset:offset + size]

        self.assertTrue(display.copy_map_to_video(bytes.fromhex('0000ff 00ff00'), 2, 1, write, contains))
        self.assertEqual(memory[:4], struct.pack('<HH', 0xf800, key))
        _, image = display.capture(read, contains)
        length = struct.unpack_from('>I', image, 33)[0]
        self.assertEqual(zlib.decompress(image[41:41 + length]), bytes.fromhex('00 ff0000 00ff00'))

    def test_dispc_composes_latched_vid2_at_graphics_key_and_removes_it_on_go(self):
        display = LcdDisplay()
        front = 0x84000000
        rear = front + 16
        key = 0xf818
        inputs = {front: struct.pack('<8H', 0xf800, key, key, key, key, key, key, 0x001f),
                  rear: bytes.fromhex('5a51f051 36229122 0000 80208020 80308030')}
        display.uyvy_converter = uyvy_rgb_software
        for reg, value in ((GFX_BA0, front), (GFX_SIZE, 0x10003), (GFX_ATTRIBUTES, 0x0d), (GFX_ROW_INC, 1),
                           (GFX_PIXEL_INC, 1), (CONFIG, GFX_DESTINATION_KEY), (TRANS_COLOR, key),
                           (0x14c, rear), (0x154, 0), (0x158, 0x10003), (0x15c, 0x17),
                           (0x168, 3), (0x16c, 1), (0x174, 0x10003), (CONTROL, 0x21)):
            display.write(DISPC + reg, 4, value)

        def read(address, size):
            return inputs[address][:size]

        def contains(address, size):
            return address in inputs and size <= len(inputs[address])

        report, video = display.capture_rgb(read, contains)
        self.assertEqual(report['uyvy_planes'], 1)
        self.assertEqual(video[-24:-18], bytes.fromhex('ff0000 ff0000'))
        self.assertEqual(video[-12:-9], bytes((19, 19, 19)))
        self.assertEqual(video[-3:], bytes.fromhex('0000ff'))
        # The first two pixels contain the key across a word boundary.
        # Only the correctly aligned third pixel can show the video plane.
        inputs[front] = struct.pack('<8H', 0x1800, 0x00f8, key, 0x001f, key, key, key, key)
        _, mixed = display.capture_rgb(read, contains)
        self.assertEqual(mixed[-24:-12], RGB565[0x1800] + RGB565[0x00f8] +
                         uyvy_rgb_software(inputs[rear], 4, 2, 10)[6:9] + RGB565[0x001f])
        display.write(DISPC + 0x15c, 4, 0)
        self.assertIs(display.capture_rgb(read, contains)[1], mixed)
        display.write(DISPC + CONTROL, 4, 0x21)
        self.assertNotIn('uyvy_planes', display.capture_rgb(read, contains)[0])

    def test_dispc_scales_uyvy_from_input_picture_size_at_the_graphics_key(self):
        display = LcdDisplay()
        display.uyvy_converter = uyvy_rgb_software
        front, rear, key = 0x84000000, 0x84001000, 0xf818
        pixels = {front: struct.pack('<H', key) * 16, rear: bytes.fromhex('5a51f051') * 2}
        for register, value in ((GFX_BA0, front), (GFX_SIZE, 0x30003), (GFX_ATTRIBUTES, 0x0d),
                                (GFX_ROW_INC, 1), (GFX_PIXEL_INC, 1), (CONFIG, GFX_DESTINATION_KEY),
                                (TRANS_COLOR, key), (0x14c, rear), (0x158, 0x30003), (0x15c, 0x77),
                                (0x168, 1), (0x16c, 1), (0x174, 0x10001), (CONTROL, 0x21)):
            display.write(DISPC + register, 4, value)
        report, frame = display.capture_rgb(lambda address, size: pixels[address][:size],
                                            lambda address, size: size <= len(pixels.get(address, b'')))
        self.assertEqual(report.get('uyvy_planes'), 1)
        self.assertEqual(frame[-48:], bytes.fromhex('ff0000') * 16)

    def test_map_rgb565_flips_rows_without_overwriting_padding(self):
        display = LcdDisplay()
        base = 0x84000000
        display.active = (base, 0, 0x10001, 0x0d, 1, 1)
        display.video = (base, 0, 0x10001, 0x0d, 3, 1)
        display.color_key = 0xf818
        writes = {}
        rgb = bytes.fromhex('fb7fa7 070307 123456 abcdef')
        self.assertTrue(display.copy_map_to_video(
            rgb, 2, 2, writes.__setitem__, lambda address, count: (address, count) == (base, 10)))
        self.assertEqual(writes, {base: bytes.fromhex('aa11 7dae'), base + 6: bytes.fromhex('f4fb 0000')})

    def test_stock_calibration_cross_can_be_seen_through_the_graphics_key(self):
        display = LcdDisplay()
        base, width, height, key = 0x84000000, 800, 480, 0xf818
        stride = width * 2
        size = stride * height
        geometry = (height - 1) << 16 | (width - 1)
        graphics = struct.pack('<H', key) * (width * height)
        backdrop = bytearray(b'\xff\xff' * (width * height))
        for x, y in ((388, 240), (412, 240), (400, 228), (400, 252)):
            struct.pack_into('<H', backdrop, y * stride + x * 2, 0)
        for register, value in zip(VID1_REGISTERS, (base + size, 0, geometry, 0x0d, 1, 1)):
            display.write(DISPC + register, 4, value)
        for register, value in ((GFX_BA0, base), (GFX_SIZE, geometry), (GFX_ATTRIBUTES, 0x0d),
                                (GFX_ROW_INC, 1), (GFX_PIXEL_INC, 1), (CONFIG, GFX_DESTINATION_KEY),
                                (TRANS_COLOR, key), (CONTROL, 0x21)):
            display.write(DISPC + register, 4, value)
        planes = {base: graphics, base + size: backdrop}
        display.capture(lambda address, count: planes[address][:count],
                        lambda address, count: address in planes and count == size)
        self.assertEqual(display.calibration_contact(set()), (400, 240))
        self.assertIsNone(display.calibration_contact({(400, 240)}))

    def test_eps_calendar_i2c_repeated_start_control_nack_and_date_write(self):
        now = [datetime(2026, 12, 7, 20, 28, 9, tzinfo=timezone.utc).timestamp()]
        clock = EpsonRtc(lambda: now[0])
        bus = I2cBus({0x51: clock})
        bus.write(bus.ADDRESS, 2, 0x51)
        bus.write(4, 2, bus.TX | bus.RX | bus.READY)
        bus.write(bus.COUNT, 2, 1)
        bus.write(bus.CONTROL, 2, 0x8601)
        self.assertEqual(bus.read(bus.STAT, 2), bus.BUSY | bus.TX)
        self.assertTrue(bus.irq_pending())
        bus.write(bus.DATA, 2, 0)
        self.assertEqual(bus.read(bus.STAT, 2), bus.BUSY | bus.READY)
        bus.write(bus.STAT, 2, bus.READY)
        bus.write(bus.COUNT, 2, 1)
        bus.write(bus.CONTROL, 2, 0x8403)
        self.assertEqual(bus.read(bus.STAT, 2), bus.BUSY | bus.RX)
        self.assertEqual(bus.read(bus.DATA, 2), 0x09)
        self.assertEqual(bus.read(bus.STAT, 2), bus.READY)

        bus.write(bus.STAT, 2, bus.READY)
        bus.write(bus.COUNT, 2, 2)
        bus.write(bus.CONTROL, 2, 0x8603)
        bus.write(bus.DATA, 2, 0)
        bus.write(bus.DATA, 2, 0x45)
        self.assertEqual(clock.read(0), 0x45)
        persisted = EpsonRtc(lambda: now[0], clock.offset)
        now[0] += 16
        self.assertEqual((persisted.read(0), persisted.read(1)), (0x01, 0x29))

        bus.write(bus.ADDRESS, 2, 0x21)
        bus.write(bus.COUNT, 2, 1)
        bus.write(bus.CONTROL, 2, 0x8403)
        self.assertEqual(bus.read(bus.STAT, 2), 6)

    def test_virtual_gps_waits_for_uart_and_preserves_bounded_nmea(self):
        fix = GnssFix(-37.5, 127.1, 18.52, 90)
        now = datetime(2026, 12, 8, 3, 4, 5, tzinfo=timezone.utc)
        message = nmea(fix, now)
        first, second = message.splitlines()
        self.assertIn(b'3745', nmea(GnssFix(37.75, 127.1), now))
        self.assertIn(b'3730.0000,S,12706.0000,E,10.00,90.00,081226', first)
        self.assertIn(b'GPGGA,030405.00,3730.0000,S', second)
        for line in (first, second):
            body, check = line[1:].split(b'*')
            accum = 0
            for value in body:
                accum ^= value
            self.assertEqual(int(check, 16), accum)
        uart, gps = OmapUart(), VirtualGnss()
        gps.update(uart, True, fix)
        gps.service(uart, 0, 32768)
        self.assertFalse(uart.input)
        uart.write(4, 1, 1)
        gps.service(uart, 0, 32768)
        gps.service(uart, 2 * 32768, 32768)
        self.assertTrue(uart.irq_pending())
        self.assertEqual(gps.transmitted, 2)
        while uart.input:
            uart.read(0, 1)
        gps.service(uart, 2 * 32768, 32768)
        self.assertGreater(gps.fix.longitude, fix.longitude)
        gps.update(uart, False, fix)
        self.assertFalse(uart.input)

    def test_sync_timer_follows_virtual_clock_independently_of_reads(self):
        clock = 32768
        timer = SyncTimer(lambda: clock)
        self.assertEqual(timer.read(0x10, 4), 32768)
        self.assertEqual(timer.read(0x11, 1), 0x80)
        timer.write(0x10, 4, 0)
        self.assertEqual(timer.read(0x10, 4), 32768)
        clock = (1 << 32) + 17
        self.assertEqual(timer.read(0x10, 4), 17)

    def test_timer_match_routes_through_unmasked_irq37(self):
        clock = 0
        timer = GpTimer(lambda: clock)
        intc = OmapIntc({37: timer})
        self.assertIsNone(timer.ticks_to_match())
        timer.write(0x1c, 4, 1)
        timer.write(0x24, 4, 0x41)
        clock = 5
        timer.write(0x38, 4, 8)
        self.assertEqual(timer.counter(), 5)
        self.assertEqual(timer.ticks_to_match(), 3)
        clock = 9
        self.assertFalse(intc.pending())
        intc.write(0xa8, 4, 1 << 5)
        self.assertTrue(intc.pending())
        timer.write(0x18, 4, 1)
        self.assertFalse(intc.pending())

    def test_i2c_nack_routes_to_irq_and_clears_on_acknowledgement(self):
        i2c = EmptyI2c()
        intc = OmapIntc({61: i2c})
        intc.write(0xa8, 4, 1 << 29)
        i2c.write(0x04, 2, 6)
        i2c.write(0x24, 2, 0x8003)
        self.assertEqual(i2c.read(0x08, 2), 6)
        self.assertEqual(intc.pending(), [61])
        i2c.write(0x08, 2, 6)
        self.assertEqual(intc.pending(), [])
