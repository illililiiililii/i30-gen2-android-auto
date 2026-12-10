"""Build a local APP trial with a navigation-owned WinCE home panel."""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into, unpack_from
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
import pefile

from build_ce_minimal import align
from inspect_ce_pe import rom_exports
from probe_gd13my_native_layout import SEALED
from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, NAV, NAVI_EXE, app_files, repack, validate_output_scope,
)

AV_EXE = '/Application/Av/GDdmedia.exe'
SRC = Path(__file__).resolve().parents[1] / 'src/ce'
API = (
    'GetModuleHandleW', 'GetForegroundWindow', 'RegisterClassW', 'CreateWindowExW',
    'DefWindowProcW', 'DestroyWindow', 'InvalidateRect', 'BeginPaint', 'EndPaint',
    'OutputDebugStringW', 'CreateEventW', 'GetLastError',
    'WaitForSingleObject', 'CloseHandle', 'FindWindowW', 'GetClientRect',
    'ClientToScreen', 'SetWindowPos', 'CreateSolidBrush', 'CreateFontIndirectW',
    'SelectObject', 'DeleteObject', 'FillRect', 'DrawTextW', 'SetBkMode', 'SetTextColor',
    'DispatchMessageW', 'GetParent', 'GetWindowThreadProcessId', 'GetTickCount',
    'CreateFileMappingW', 'MapViewOfFile', 'UnmapViewOfFile',
    'InterlockedExchange', 'InterlockedCompareExchange',
    'CreateRectRgn', 'CombineRgn', 'SetWindowRgn', 'GetTextExtentExPointW', 'PostMessageW',
    'RegOpenKeyExW', 'RegCreateKeyExW', 'RegQueryValueExW', 'RegSetValueExW', 'RegCloseKey',
    'CreateFileW', 'ReadFile', 'WriteFile', 'FlushFileBuffers', 'DeleteFileW', 'MoveFileW', 'StretchDIBits',
)


def branch(src, dest):
    delta = dest - src - 8
    if delta % 4 or not -(1 << 25) <= delta < 1 << 25:
        raise ValueError('ARM branch is out of range')
    return 0xea000000 | ((delta // 4) & 0xffffff)


def build_text(compiler, address, api_slots, sources, symbols, entries, assets=None, *, native_clock=False):
    imports = []
    for name, slot in api_slots.items():
        imports.extend((f'.global {name}', f'{name}:', f'ldr ip, ={slot}',
                        'ldr ip, [ip]', 'bx ip', '.ltorg'))
    with TemporaryDirectory(prefix='gd13my-home-') as temp:
        work = Path(temp)
        asm = work / 'imports.S'
        if assets:
            imports.append('.section .rodata')
            for symbol, pixels in assets.items():
                asset = work / (symbol + '.bin')
                asset.write_bytes(pixels)
                imports.extend(('.balign 4', f'.global {symbol}', f'{symbol}:',
                                f'.incbin "{asset.as_posix()}"'))
        asm.write_text('.syntax unified\n.arm\n.text\n' + '\n'.join(imports), encoding='ascii')
        linker = work / 'home.ld'
        linker.write_text('ENTRY(_start)\nSECTIONS { . = ' + hex(address) +
                          '; .text : { *(.entry) *(.text*) *(.rodata*) } }', encoding='ascii')
        image = work / 'home.elf'

        command = [str(compiler), '-marm', '-march=armv4t', '-Os', '-Wall', '-Wextra',
                   '-Werror', '-ffreestanding', '-fshort-wchar', '-fno-unwind-tables',
                   '-fno-asynchronous-unwind-tables', '-nostdlib', '-static',
                   *(str(SRC / file) for file in sources), str(asm), '-lgcc',
                   '-Wl,-T,' + str(linker), '-o', str(image)]
        command += [f'-Wl,--defsym={name}={value:#x}' for name, value in symbols.items()]
        if native_clock:
            command.append('-DI30_NATIVE_CLOCK')
        subprocess.run(command, check=True, timeout=60)
        with image.open('rb') as stream:
            elf = ELFFile(stream)
            symtab = elf.get_section_by_name('.symtab')
            sites = {name: symtab.get_symbol_by_name(name)[0]['st_value']
                     for name in entries}
            return elf.get_section_by_name('.text').data(), sites


def append_code(stock, compiler, exports, apis, sources, stock_symbols, state_name, hooks, section_names,
                state_bytes=128, code_span=0x4000, assets=None, native_clock=False):
    # These sealed EXEs load at their stock preferred base. The CE loader fills only the new IAT.
    pe = pefile.PE(data=stock)
    hdr = pe.OPTIONAL_HEADER
    base = hdr.ImageBase
    offset = pe.sections[-1].get_file_offset() + 40
    if (base != 0x10000 or offset + 80 > pe.sections[0].PointerToRawData or
            any(stock[offset:offset+80])):
        raise ValueError('Unexpected sealed application PE')
    code_rva = hdr.SizeOfImage
    data_rva = code_rva + code_span
    desc = b''.join(item.struct.__pack__() for item in pe.DIRECTORY_ENTRY_IMPORT)
    directory_size = len(desc) + 40
    lookup = data_rva + directory_size
    iat = lookup + (len(apis) + 1) * 4
    state = base + iat + (len(apis) + 1) * 4
    ordinal_table = b''.join(pack('<I', 0x80000000 | exports[s]) for s in apis) + bytes(4)
    desc += pack('<5I', lookup, 0, 0, pe.DIRECTORY_ENTRY_IMPORT[0].struct.Name, iat) + bytes(20)
    imports = desc + ordinal_table * 2 + bytes(state_bytes)
    slots = {name: base + iat + 4*i for i, name in enumerate(apis)}
    symbols = {**stock_symbols, state_name: state}
    if native_clock:
        symbols.update(clock_command_entries=state+192, clock_command_map=state+192+0x360)
    code, sites = build_text(compiler, base + code_rva, slots, sources, symbols,
                             tuple(symbol for _, _, symbol in hooks), assets, native_clock=native_clock)
    if len(code) > data_rva - code_rva:
        raise ValueError('Home code overlaps data')
    result = bytearray(stock)
    for address, original, symbol in hooks:
        pos = pe.get_offset_from_rva(address - base)
        if unpack_from('<I', stock, pos)[0] != original:
            raise ValueError(f'Unexpected stock instruction at {address:#x}')
        pack_into('<I', result, pos, branch(address, sites[symbol]))
    code_size, data_size = (align(len(blob), hdr.FileAlignment) for blob in (code, imports))
    for i,(name,rva,blob,raw,flags) in enumerate((
            (section_names[0], code_rva, code, code_size, 0x60000020),
            (section_names[1], data_rva, imports, data_size, 0xc0000040))):
        start = align(len(result), hdr.FileAlignment)
        pack_into('<8s6I2HI', result, offset+i*40, name, len(blob), rva, raw, start, 0, 0, 0, 0, flags)
        result.extend(bytes(start-len(result)) + blob + bytes(raw-len(blob)))
    pack_into('<II', result, hdr.DATA_DIRECTORY[1].get_file_offset(), data_rva, directory_size)
    pack_into('<H', result, pe.FILE_HEADER.get_field_absolute_offset('NumberOfSections'), len(pe.sections)+2)
    for field,value in (('SizeOfCode',hdr.SizeOfCode+code_size),
                        ('SizeOfInitializedData',hdr.SizeOfInitializedData+data_size),
                        ('SizeOfImage',align(data_rva+len(imports),hdr.SectionAlignment))):
        pack_into('<I', result, hdr.get_field_absolute_offset(field), value)
    return bytes(result)


def patch_navigation(stock, compiler, exports, *, native_clock=False):
    from gd13my_home_faces import home_face_assets

    pe = pefile.PE(data=stock)
    if pe.sections[-2].Name.rstrip(bytes(1)) != b'.i30nav':
        raise ValueError('Existing native menu patch is required')
    menu = pe.OPTIONAL_HEADER.ImageBase + pe.sections[-2].VirtualAddress
    hooks = ((0xab8d8, branch(0xab8d8, menu), '_start'), (0x17ddfc, 0xe1a07002, 'home_viewport'),
             (0xab51c, 0xe5992004, 'home_preprocess'))
    clock_symbols = {}
    if native_clock:
        hooks += ((0xb3fc4, 0xe3a00dba, 'clock_list_alloc'),
                  (0x47bfc, 0xe5952044, 'clock_list_append'),
                  (0x48280, 0xeb0005bb, 'clock_list_paint'),
                  (0xf65a0, 0xe59f0000, 'i30_home_clock_message_map'))
        clock_symbols = {'stock_clock_alloc_resume': 0xb3fc8, 'stock_clock_append_resume': 0x47c00,
                         'stock_clock_paint_resume': 0x48284,
                         'stock_clock_refresh_selection': 0x49974, 'stock_clock_set_caption': 0x3af24,
                         'stock_clock_set_state': 0x1918c, 'stock_clock_other_map': 0x301de0,
                         'stock_clock_other_commands': 0x43acf8}
    return append_code(
        stock, compiler, exports, API, ('gd13my_home_hook.S', 'gd13my_home.c', 'gd13my_home_clock.c'),
        {'existing_menu': menu, 'stock_consumed': 0xabdf4, 'stock_viewport_resume': 0x17de00,
         'stock_preprocess_resume': 0xab520, 'stock_menu_key': 0xe36b4,
         'stock_destination_key': 0xe38d0, 'stock_position_key': 0xe3420,
         'stock_shot_window': 0xb5930,
         'stock_update_map': 0x18ee4, 'stock_active_shot': 0xb58ac, **clock_symbols},
        'home_state', hooks,
        (b'.i30hom', b'.i30hi'), state_bytes=192+0x368 if native_clock else 192,
        code_span=0x6000, assets=home_face_assets(),
        native_clock=native_clock,
    )


def center_map_clock(stock):
    """Remove the two leading spaces the OEM adds to single-digit map hours."""
    pe = pefile.PE(data=stock, fast_load=True)
    result = bytearray(stock)
    for address, original, empty in ((0x19344, 0xd59f20cc, 0xd59f20c8),
                                     (0x19370, 0xd59f20a0, 0xd59f209c)):
        offset = pe.get_offset_from_rva(address-pe.OPTIONAL_HEADER.ImageBase)
        if unpack_from('<I',stock,offset)[0] != original:
            raise ValueError(f'Unexpected map clock padding at {address:#x}')
        pack_into('<I',result,offset,empty)
    return bytes(result)


def patch_av(stock, compiler, exports):
    pe = pefile.PE(data=stock)
    if unpack_from('<I', pe.get_data(0x14f98, 4))[0] != 0x9f6bc:
        raise ValueError('Unexpected stock power-state call in the CLOCK branch')
    if unpack_from('<3I', pe.get_data(0x5aed4, 12)) != (0xe59f30a4, 0xe1a0e00f, 0xe593f000):
        raise ValueError('Unexpected stock USB load-status call')
    if unpack_from('<I', pe.get_data(0x5af80, 4))[0] != 0x9f780:
        raise ValueError('Unexpected stock USB load-status import')
    return append_code(
        stock, compiler, exports,
        ('GetModuleHandleW', 'GetProcAddressW', 'FindWindowW', 'PostMessageW', 'GetTickCount',
         'CreateFileMappingW', 'MapViewOfFile', 'CloseHandle', 'CreateEventW', 'GetLastError',
         'WaitForSingleObject', 'InterlockedExchange', 'RegisterClassW', 'CreateWindowExW',
         'DefWindowProcW', 'GetForegroundWindow', 'GetWindowThreadProcessId'),
        ('gd13my_home_av_hook.S', 'gd13my_home_av.c'),
        {'av_resume': 0x25f50, 'av_dispatch_end': 0x25f4c, 'av_clock_resume': 0x24f28,
         'av_usb_load_resume': 0x6aee4,
         'stock_clock_power_iat': 0x9f6bc}, 'av_bridge',
        ((0x25f4c, 0xe1a00008, '_start'), (0x24f24, 0xe59f3070, 'av_clock_short'),
         (0x6aee0, 0xe594305c, 'av_usb_load_status')),
        (b'.i30av', b'.i30ai'), state_bytes=132,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--compiler', required=True, type=Path)
    parser.add_argument('--rom-exports', required=True, type=Path)
    parser.add_argument('--radio', action='store_true')
    parser.add_argument('--pages', action='store_true')
    parser.add_argument('--lift-consent', action='store_true')
    args = parser.parse_args()
    out = validate_output_scope(args.output)
    parts = tuple((args.baseline/n).read_bytes() for n in ARCHIVE_NAMES)
    if tuple(sha256(p).hexdigest() for p in parts) != SEALED:
        raise ValueError('Expected candidate 0e72c4f')
    files = dict(app_files(*parts))
    exports = rom_exports(args.rom_exports)
    patch = {NAVI_EXE: patch_navigation(files[NAVI_EXE], args.compiler, exports)}
    if args.radio:
        patch[AV_EXE] = patch_av(files[AV_EXE], args.compiler, exports)
    if args.pages:
        from reflow_gd13my_native_pages import reflow_navigation
        from reflow_gd13my_av_layout import reflow_av_resources, reflow_radio
        patch[NAV] = reflow_navigation(files[NAV])
        patch[AV_EXE] = reflow_radio(patch.get(AV_EXE, files[AV_EXE]))
        patch[AV] = reflow_av_resources(files[AV])
    if args.lift_consent:
        from retheme_gd13my_native_layout import BOOT_WARNING, SYSTEM, lift_native_consent, load_art
        patch[SYSTEM], patch[BOOT_WARNING] = lift_native_consent(
            files[SYSTEM], files[BOOT_WARNING], load_art('boot', (800, 639)))
    archive = repack(*parts, patch, resize=(AV_EXE,))
    if dict(app_files(*archive)) != files | patch:
        raise ValueError('Home APP did not round-trip')
    out.mkdir(parents=True, exist_ok=False)
    for name,data in zip(ARCHIVE_NAMES, archive, strict=True):
        (out/name).write_bytes(data)


if __name__ == '__main__':
    main()
