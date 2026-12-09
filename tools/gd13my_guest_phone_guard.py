"""Optional .061 PC guard for a null event arriving at the stock phone UI."""

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_CPSR

from gd13my_arm import instruction

EVENT_STORE = 0x33b58
RETURN_NO_EVENT = 0x33ca0
EVENT_CODE = (0xe3a0201c, 0xe1a0100e, 0xe5854a74, 0xeb009a1f)
RETURN_CODE = (0xe59d0008, 0xeb009994, 0xe3a00000, 0xe28dd00c, 0xe8bd8030)


def drop_null_phone_event(cpu, address, _size, rejected):
    if address != EVENT_STORE or cpu.reg_read(UC_ARM_REG_CPSR) & 0x20:
        return
    if cpu.reg_read(UC_ARM_REG_R1) or cpu.reg_read(UC_ARM_REG_R2) != 28:
        return
    if tuple(instruction(cpu, address - 8 + 4 * i) for i in range(len(EVENT_CODE))) != EVENT_CODE:
        return
    if tuple(instruction(cpu, RETURN_NO_EVENT + 4 * i) for i in range(len(RETURN_CODE))) != RETURN_CODE:
        return
    counts, trace = rejected
    event = cpu.reg_read(UC_ARM_REG_R4)
    counts[event] += 1
    if counts[event] == 1:
        trace(event)
    # Use the original no-event return before the command is committed to the
    # object. A payload-free MICOM notification is never treated as BT ready.
    cpu.reg_write(UC_ARM_REG_PC, RETURN_NO_EVENT)


def install_phone_event_guard(run):
    from collections import Counter

    rejected = Counter()

    def trace(event):
        with run.output.with_suffix('.stock-phone-guard.log').open('a', encoding='utf-8') as log:
            print(f'Ignored .061 phone event {event:#x} with null payload', file=log)

    run.cpu.hook_add(UC_HOOK_CODE, drop_null_phone_event, (rejected, trace),
                     begin=EVENT_STORE, end=EVENT_STORE)
    return rejected
