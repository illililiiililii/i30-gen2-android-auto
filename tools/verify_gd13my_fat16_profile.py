"""Set TFAT16 through real WinCE registry APIs in the PC recovery bench."""

from hashlib import sha256
import json
from struct import pack, unpack
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP
from gd13my_arm import RM, translate
import verify_gd13my_oem_media as media

ORIGINAL_TRACE = media.trace_oem_installer
INSTALLER_SHA256 = 'cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a'
ENTRY = 0x133e8
FORMAT_QUERY_RETURN = 0xc02c3740
PROFILE = r'System\StorageManager\Profiles\moviDisk\FATFS'
CORE_OPEN, CORE_SET, CORE_CLOSE = 0x4002e8f0, 0x4002ea10, 0x4002e70c

def trace(run, installer):
    if not run.virtual_recovery_input or sha256(installer.read_bytes()).hexdigest() != INSTALLER_SHA256:
        raise ValueError('Expected the stock .061 installer and PC-only external recovery input')
    native = ORIGINAL_TRACE(run, installer)
    cpu = run.cpu
    out = run.output.with_suffix('.registry.jsonl')
    with out.open('xb'):
        pass
    state, saved, scratch = 'start', None, None

    def report(event, **data):
        with out.open('a', encoding='utf-8') as stream:
            print(json.dumps(dict(event=event, tick=run.clock_ticks(), **data)), file=stream)

    def mem(va, count, value=None):
        raw = bytearray()
        offset = 0
        while offset < count:
            addr = va + offset
            part = min(4096 - (addr & 4095), count - offset)
            mapping = translate(cpu, addr)
            if mapping is None or mapping.physical is None or not run.contains_ram(mapping.physical, part):
                raise ValueError(f'Registry test memory outside mapped guest RAM at {addr:#x}')
            if value is None:
                raw.extend(cpu.mem_read(mapping.physical, part))
            else:
                cpu.mem_write(mapping.physical, value[offset:offset+part])
            offset += part
        return bytes(raw)

    def put(va, value):
        mem(va, len(value), value)

    def invoke(entry, args, atop=()):
        for reg, value in zip(RM, args):
            cpu.reg_write(reg, value)
        if atop:
            put(scratch, pack(f'<{len(atop)}I', *atop))
        cpu.reg_write(UC_ARM_REG_SP, scratch)
        cpu.reg_write(UC_ARM_REG_LR, ENTRY)
        cpu.reg_write(UC_ARM_REG_PC, entry)

    def change_profile(_, pc, _size, _data):
        nonlocal state, saved, scratch
        if not run.virtual_recovery_input or 'app_force_format_call' not in native:
            return
        if state == 'start':
            opened, = unpack('<I', mem(0x58174, 4))
            closed, = unpack('<I', mem(0x5816c, 4))
            if (opened, closed) != (CORE_OPEN, CORE_CLOSE):
                raise ValueError(f'Unexpected stock CoreDLL imports: {opened:#x}, {closed:#x}')
            saved = {reg: cpu.reg_read(reg) for reg in (*RM, UC_ARM_REG_CPSR)}
            # The OEM program has reached the force-format path. Use its guest
            # thread and real CoreDLL calls without changing any installer code.
            scratch = (saved[UC_ARM_REG_SP] - 0x190) & ~7
            put(scratch+0x10, (PROFILE+'\0').encode('utf-16le'))
            put(scratch+0x90, ('FormatFatVersion\0').encode('utf-16le'))
            put(scratch+0xb4, pack('<II', 0, 16))
            state = 'open'
            invoke(CORE_OPEN, (0x80000002, scratch+0x10, 0, 2), (scratch+0xb4,))
        elif state == 'open' and cpu.reg_read(UC_ARM_REG_SP) == scratch:
            status = cpu.reg_read(RM[0])
            handle, = unpack('<I', mem(scratch+0xb4, 4))
            report('RegOpenKeyExW', status=status, handle=hex(handle), profile=PROFILE)
            if status or not handle:
                raise ValueError(f'Could not open the native DiskA FAT profile: {status}')
            state = 'set'
            invoke(CORE_SET, (handle, scratch+0x90, 0, 4), (scratch+0xb8, 4))
        elif state == 'set' and cpu.reg_read(UC_ARM_REG_SP) == scratch:
            status = cpu.reg_read(RM[0])
            report('RegSetValueExW', status=status, value=16)
            if status:
                raise ValueError(f'Could not configure the native DiskA FAT profile: {status}')
            handle, = unpack('<I', mem(scratch+0xb4, 4))
            state = 'close'
            invoke(CORE_CLOSE, (handle,))
        elif state == 'close' and cpu.reg_read(UC_ARM_REG_SP) == scratch:
            report('RegCloseKey', status=cpu.reg_read(RM[0]))
            state = 'done'
            for reg, value in saved.items():
                cpu.reg_write(reg, value)

    def check_option(_, pc, _size, _data):
        if state != 'done' or 'app_member_dispatch' in native:
            return
        value, = unpack('<I', mem(cpu.reg_read(UC_ARM_REG_SP) + 0x14, 4))
        ok = cpu.reg_read(RM[0])
        report('native_profile_read_return', result=ok, fat_version=value)
        if not ok or value != 16:
            raise ValueError('Native FAT formatter did not receive the configured FAT version')

    for addr, hook in ((ENTRY, change_profile), (FORMAT_QUERY_RETURN, check_option)):
        cpu.hook_add(UC_HOOK_CODE, hook, begin=addr, end=addr)
    return native

if __name__ == '__main__':
    media.trace_oem_installer = trace
    raise SystemExit(media.main())
