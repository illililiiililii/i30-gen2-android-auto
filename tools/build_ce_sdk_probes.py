"""Build isolated CE SDK probes and audit their imports against the GD13MY ROM."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import pefile

from inspect_ce_pe import ROM_EVIDENCE, ROOT


PROBES = {
    'ddraw': ('ce_ddraw_sdk_probe.cpp', {'coredll.dll': {'CreateWindowExW', 'OutputDebugStringW'},
                                        'ddraw.dll': {'DirectDrawCreate'}}),
    'dsp': ('ce_dsp_sdk_probe.cpp', {'coredll.dll': {'FindFirstDevice', 'FindClose', 'GetLastError',
                                                   'OutputDebugStringW'}}),
}
FIELD_PREFLIGHT = ('ce_field_preflight.cpp', {'coredll.dll': {
    'GetDiskFreeSpaceExW', 'FindFirstStore', 'FindFirstPartition', 'FindFirstDevice',
    'GetFileAttributesW', 'GetVersionExW', 'GlobalMemoryStatus', 'GetStoreInformation', 'ReadFile',
    'OutputDebugStringW', 'MessageBoxW',
}})
FIELD_PREFLIGHT_IMPORTS = FIELD_PREFLIGHT[1]['coredll.dll'] | {
    'CloseHandle', 'CreateFileW', 'CreateWindowExW', 'DefWindowProcW', 'DeleteCriticalSection',
    'DestroyWindow', 'DispatchMessageW', 'FindClose',
    'FindClosePartition', 'FindCloseStore', 'FindNextPartition', 'FindNextStore',
    'GetLastError', 'GetMessageW', 'GetModuleHandleW', 'GetProcAddressW', 'GetSystemInfo', 'GetSystemTime',
    'InterlockedExchange', 'IsProcessorFeaturePresent', 'OpenStore', 'RegCloseKey',
    'PostQuitMessage', 'RegisterClassW', 'RegOpenKeyExW', 'RegQueryValueExW',
    'SetFilePointer', 'ShowWindow', 'TerminateProcess', 'TranslateMessage',
    '_XcptFilter', '__C_specific_handler', '__security_gen_cookie2', 'free',
    'lstrcmpiW', 'memset', 'wsprintfW',
}
DSP_DISCOVERY_IMPORTS = PROBES['dsp'][1]['coredll.dll'] | {
    'DeleteCriticalSection', 'InterlockedExchange', 'TerminateProcess', '_XcptFilter',
    '__C_specific_handler', '__security_gen_cookie2', 'free', 'lstrcmpW', 'memset', 'wsprintfW',
}
OUTPUT_PROVIDER = ('ce_ddraw_sdk_output.cpp', {'coredll.dll': {'GetClientRect', 'ClientToScreen',
                                                             'OutputDebugStringW'},
                                              'ddraw.dll': {'DirectDrawCreate'}})
OUTPUT_EXPORTS = {'I30DdrawPresent', 'I30DdrawYield'}
OUTPUT_PACKER_EXPORTS = OUTPUT_EXPORTS | {'I30DdrawPresentWithPacker'}
OUTPUT_STATUS_EXPORTS = OUTPUT_PACKER_EXPORTS | {'I30DdrawPresentStatus'}


def audit(exe, probe, evidence):
    pe = pefile.PE(data=exe.read_bytes())
    opt = pe.OPTIONAL_HEADER
    if (pe.FILE_HEADER.Machine, opt.Magic, opt.Subsystem,
            opt.MajorSubsystemVersion, opt.MinorSubsystemVersion) != (0x1c2, 0x10b, 9, 6, 0):
        raise ValueError('Expected GD13MY-compatible PE32 0x01c2 with Windows CE subsystem 6.0')
    provider = probe == 'ddraw-output'
    if pe.is_dll() != provider:
        raise ValueError('Unexpected CE image kind')
    entry = opt.AddressOfEntryPoint & ~1
    section = pe.get_section_by_rva(entry)
    if section is None or not section.IMAGE_SCN_MEM_EXECUTE:
        raise ValueError('Entry point is outside executable code')
    if getattr(pe, 'DIRECTORY_ENTRY_DELAY_IMPORT', None):
        raise ValueError('Unexpected delay-loaded module')

    modules = json.loads(evidence.read_text(encoding='utf-8'))['modules']
    required = ({'ddraw-output': OUTPUT_PROVIDER, 'field-preflight': FIELD_PREFLIGHT,
                 **PROBES}[probe])[1]
    loaded = {}
    for row in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
        dll = row.dll.decode('ascii').lower()
        if dll not in required or dll in loaded:
            raise ValueError(f'Unexpected or duplicate import module {dll}')
        exports = {item['ordinal']: item['name'] for item in modules[dll]['exports']
                   if item['name'] and int(item['rva'], 16)}
        names = set()
        for item in row.imports:
            name = item.name.decode('ascii') if item.name else exports.get(item.ordinal)
            if name not in exports.values():
                raise ValueError(f'{dll} import missing from GD13MY ROM: {name or item.ordinal}')
            names.add(name)
        loaded[dll] = sorted(names)
    for dll, symbols in required.items():
        if symbols - set(loaded.get(dll, ())):
            raise ValueError(f'Missing {probe} imports from {dll}')
    if probe == 'dsp':
        unexpected = set(loaded['coredll.dll']) - DSP_DISCOVERY_IMPORTS
        if unexpected:
            raise ValueError(f'DSP discovery probe has unexpected imports: {sorted(unexpected)}')
    if probe == 'field-preflight':
        unexpected = set(loaded['coredll.dll']) - FIELD_PREFLIGHT_IMPORTS
        if unexpected:
            raise ValueError(f'Unexpected field preflight imports: {sorted(unexpected)}')
    result = {'file': exe.name, 'sha256': hashlib.sha256(exe.read_bytes()).hexdigest(), 'machine': '0x01c2',
              'ce_subsystem': '6.0', 'entry_rva': hex(opt.AddressOfEntryPoint), 'imports': loaded}
    if provider:
        exports = getattr(pe, 'DIRECTORY_ENTRY_EXPORT', None)
        symbols = exports.symbols if exports else ()
        names = {s.name.decode('ascii') for s in symbols if s.name is not None and not s.forwarder}
        if len(symbols) != len(names) or names not in (OUTPUT_EXPORTS, OUTPUT_PACKER_EXPORTS, OUTPUT_STATUS_EXPORTS):
            raise ValueError('Unexpected DirectDraw provider exports')
        result['exports'] = sorted(names)
    return result


def build(args):
    sdk = args.sdk.resolve(strict=True)
    ce = args.ce_tools.resolve(strict=True)
    compiler = (ce / 'bin/x86_arm/cl.exe').resolve(strict=True)
    linker = (ce / 'bin/x86_arm/link.exe').resolve(strict=True)
    sdk_include = sdk / 'include/ARMV4I'
    common_include = sdk / 'include'
    sdk_lib = sdk / 'lib/ARMV4I'
    ce_lib = ce / 'lib/ARMV4I'
    corelibc = sdk_lib / 'corelibc.lib'
    if not corelibc.is_file():
        corelibc = ce_lib / 'corelibc.lib'
    targets = (dict(dsp=PROBES['dsp']) if args.dsp_only else
               {'field-preflight': FIELD_PREFLIGHT} if args.field_preflight else
               {'ddraw-output': OUTPUT_PROVIDER} if args.ddraw_output else PROBES)
    uses_ddraw = any('ddraw.dll' in required for _, required in targets.values())
    for header in ('windows.h', 'ddraw.h') if uses_ddraw else ('windows.h',):
        if not any((directory / header).is_file() for directory in (sdk_include, common_include)):
            raise ValueError(f'Missing CE SDK header {header} under {common_include}')
    libraries = [sdk_lib / 'coredll.lib', corelibc]
    if uses_ddraw:
        libraries.append(sdk_lib / 'ddraw.lib')
    for path in libraries:
        if not path.is_file():
            raise ValueError(f'Missing CE SDK input {path}')
    output = args.output.resolve()
    build_root = (ROOT / 'build').resolve()
    if output == build_root or not output.is_relative_to(build_root):
        raise ValueError('Use a new directory below build/')
    output.mkdir(parents=True, exist_ok=False)

    results = {}
    for probe, (filename, _) in targets.items():
        source = ROOT / 'src/ce/experiments' / filename
        obj = output / f'{probe}.obj'
        provider = probe == 'ddraw-output'
        exe = output / ('i30ddraw.dll' if provider else f'i30-{probe}-sdk-probe.exe')
        subprocess.run([compiler, '/nologo', '/c', '/O2', '/MT', '/GS-', '/GR-', '/QRarch4T',
                        '/QRinterwork-return', '/D_WIN32_WCE=0x600', '/DUNDER_CE=600',
                        '/DARMV4I', '/D_ARM_', '/DARM', '/DTHUMBSUPPORT', '/DUNICODE', '/D_UNICODE',
                        f'/I{sdk_include}', f'/I{common_include}', f'/I{ce / "include"}',
                        f'/Fo{obj}', source], check=True, cwd=output)
        libs = [sdk_lib / 'coredll.lib', corelibc]
        if probe == 'ddraw' or provider:
            libs.append(sdk_lib / 'ddraw.lib')
        entry = ['/DLL', '/ENTRY:DllMain'] if provider else ['/ENTRY:WinMainCRTStartup']
        map_file = [f'/MAP:{output / "dsp.map"}'] if probe == 'dsp' else []
        subprocess.run([linker, '/nologo', '/SUBSYSTEM:WINDOWSCE,6.00', *entry,
                        '/BASE:0x10000', '/INCREMENTAL:NO', '/NODEFAULTLIB', *map_file, f'/OUT:{exe}', obj, *libs],
                       check=True, cwd=output)
        results[probe] = audit(exe, probe, args.rom_evidence)
    (output / 'abi.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom-evidence', type=Path, default=ROM_EVIDENCE)
    modes = parser.add_subparsers(dest='mode', required=True)
    compile_mode = modes.add_parser('build')
    compile_mode.add_argument('--sdk', type=Path, required=True)
    compile_mode.add_argument('--ce-tools', type=Path, required=True, help='Legacy Visual Studio VC/ce directory')
    compile_mode.add_argument('--output', type=Path, required=True)
    target = compile_mode.add_mutually_exclusive_group()
    target.add_argument('--ddraw-output', action='store_true', help='Build only the experimental provider DLL')
    target.add_argument('--dsp-only', action='store_true', help='Build only the read-only DSP admission probe')
    target.add_argument('--field-preflight', action='store_true', help='Build the read-only GD13MY installation preflight')
    inspect_mode = modes.add_parser('inspect')
    inspect_mode.add_argument('probe', choices=(*PROBES, 'ddraw-output', 'field-preflight'))
    inspect_mode.add_argument('exe', type=Path)
    args = parser.parse_args()
    try:
        result = build(args) if args.mode == 'build' else audit(args.exe, args.probe, args.rom_evidence)
    except (OSError, ValueError, KeyError, pefile.PEFormatError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
