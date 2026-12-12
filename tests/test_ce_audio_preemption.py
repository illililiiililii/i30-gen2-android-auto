"""Run isolated native projection checks with ARM GNU and Unicorn."""
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]
CC = Path(os.environ.get('LOCALAPPDATA', '')) / 'i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe'


class AudioPreemption(unittest.TestCase):
    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_native_pcm_and_focus_after_stock_preemption(self):
        self.run_arm('ce_audio_preemption.c')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_manual_disconnect_after_frame_and_rear_priority(self):
        self.run_arm('ce_manual_disconnect.cpp', '-fno-exceptions', '-fno-rtti')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_virtual_direct_mic_open_only_with_active_projection(self):
        self.run_arm('ce_audio_preemption.c', '-DI30_MIC_DIRECT_TRIAL', '-DI30_FIELD_DIAGNOSTICS',
                     '-DI30_FIELD_ACCEL_DETAIL')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_native_pcm_counters_and_mic_ack(self):
        self.run_arm('ce_audio_preemption.c', '-DI30_FIELD_DIAGNOSTICS', '-DI30_FIELD_ACCEL_DETAIL')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_field_log_disable_quota_and_short_write(self):
        self.run_arm('ce_field_diag.c')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_extended_field_sample_stays_together_after_rotation(self):
        self.run_arm('ce_field_diag.c', '-DI30_FIELD_ACCEL_DETAIL')

    @unittest.skipUnless(CC.is_file(), 'ARM GNU compiler required')
    def test_diagnostic_video_wait_preserves_handshake_output_poll_and_cancel(self):
        self.run_arm('ce_usb_wait.c')
        self.run_arm('ce_usb_wait.c', '-DI30_VIDEO_FAST_POLL')
        self.run_arm('ce_usb_wait.c', '-DI30_VIDEO_BATCH_READ')

    def run_arm(self, source, *defines):
        with TemporaryDirectory() as folder:
            elf = Path(folder) / 'audio.elf'
            binary = elf.with_suffix('.bin')
            subprocess.run([CC, '-mcpu=cortex-a8', '-marm', '-Os', '-ffunction-sections',
                            '-fdata-sections', '-fshort-wchar', '-nostartfiles',
                            '-Wl,--gc-sections,-e,exercise,-Ttext=0x10000',
                            *defines, ROOT / 'tests' / source, '-o', elf], check=True)
            subprocess.run([CC.with_name('arm-none-eabi-objcopy.exe'), '-O', 'binary', elf, binary], check=True)
            entry, = struct.unpack_from('<I', elf.read_bytes(), 24)
            cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
            cpu.mem_map(0x10000, 0x100000)
            cpu.mem_write(0x10000, binary.read_bytes())
            cpu.reg_write(UC_ARM_REG_SP, 0xff000)
            cpu.reg_write(UC_ARM_REG_LR, 0xfe000)
            # The batch fixture fills and verifies several 4 KiB buffers byte by byte.
            limit = 500000 if '-DI30_VIDEO_BATCH_READ' in defines else 100000
            cpu.emu_start(entry, 0xfe000, count=limit)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), 0xfe000)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), 0)
