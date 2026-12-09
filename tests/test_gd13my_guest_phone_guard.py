"""Verify that the optional phone guard handles only the sealed null event."""

from collections import Counter
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gd13my_guest_phone_guard import (  # noqa: E402
    EVENT_CODE, EVENT_STORE, RETURN_CODE, RETURN_NO_EVENT, drop_null_phone_event,
)


class PhoneGuardTests(unittest.TestCase):
    def setUp(self):
        offsets = {EVENT_STORE - 8: EVENT_CODE, RETURN_NO_EVENT: RETURN_CODE}
        self.instructions = {address + 4 * i: code
                             for address, words in offsets.items()
                             for i, code in enumerate(words)}
        self.registers = {UC_ARM_REG_CPSR: 0, UC_ARM_REG_R1: 0,
                          UC_ARM_REG_R2: 28, UC_ARM_REG_R4: 0x90}
        self.cpu = Mock()
        self.cpu.reg_read.side_effect = self.registers.__getitem__
        self.count = Counter()
        self.trace = Mock()

    def deliver(self, address=EVENT_STORE):
        with patch('gd13my_guest_phone_guard.instruction', side_effect=lambda cpu, pc: self.instructions.get(pc)):
            drop_null_phone_event(self.cpu, address, 4, (self.count, self.trace))

    def test_rejects_null_through_existing_epilogue(self):
        self.deliver()
        self.deliver()
        self.assertEqual(self.count, {0x90: 2})
        self.trace.assert_called_once_with(0x90)
        self.assertEqual(self.cpu.reg_write.call_count, 2)
        self.cpu.reg_write.assert_called_with(UC_ARM_REG_PC, RETURN_NO_EVENT)

    def test_preserves_valid_and_non_matching_events(self):
        for register, value in ((UC_ARM_REG_R1, 0x100000), (UC_ARM_REG_R2, 12), (UC_ARM_REG_CPSR, 0x20)):
            with self.subTest(register=register):
                previous = self.registers[register]
                self.registers[register] = value
                self.deliver()
                self.registers[register] = previous
        self.deliver(EVENT_STORE + 4)
        self.instructions[RETURN_NO_EVENT] ^= 1
        self.deliver()
        self.cpu.reg_write.assert_not_called()
        self.trace.assert_not_called()
        self.assertFalse(self.count)


if __name__ == '__main__':
    unittest.main()
