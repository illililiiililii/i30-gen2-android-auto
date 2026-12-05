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
    'dsp': ('ce_dsp_sdk_probe.cpp', {'coredll.dll': {'FindFirstDevice', 'FindClose', 'OutputDebugStringW'}}),
}


def audit(exe, probe, evidence):
    pe = pefile.PE(data=exe.read_bytes())
    opt = pe.OPTIONAL_HEADER
    if (pe.FILE_HEADER.Machine, opt.Magic, opt.Subsystem,
            opt.MajorSubsystemVersion, opt.MinorSubsystemVersion) != (0x1c2, 0x10b, 9, 6, 0):
        raise ValueError('Expected GD13MY-compatible PE32 0x01c2 with Windows CE subsystem 6.0')
    if pe.is_dll():
        raise ValueError('Expected a standalone executable')
    entry = opt.AddressOfEntryPoint & ~1
    section = pe.get_section_by_rva(entry)
    if section is None or not section.IMAGE_SCN_MEM_EXECUTE:
        raise ValueError('Entry point is outside executable code')
    if getattr(pe, 'DIRECTORY_ENTRY_DELAY_IMPORT', None):
        raise ValueError('Unexpected delay-loaded module')

    modules = json.loads(evidence.read_text(encoding='utf-8'))['modules']
    required = PROBES[probe][1]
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
    if probe == 'dsp' and set(loaded['coredll.dll']) & {
            'CreateFileW', 'DeviceIoControl', 'ActivateDevice', 'ActivateDeviceEx', 'LoadLibraryW', 'GetProcAddressW'}:
        raise ValueError('DSP discovery probe unexpectedly imports a driver access API')
    return {'file': exe.name, 'sha256': hashlib.sha256(exe.read_bytes()).hexdigest(), 'machine': '0x01c2',
            'ce_subsystem': '6.0', 'entry_rva': hex(opt.AddressOfEntryPoint), 'imports': loaded}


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
    for header in ('windows.h', 'ddraw.h'):
        if not any((directory / header).is_file() for directory in (sdk_include, common_include)):
            raise ValueError(f'Missing CE SDK header {header} under {common_include}')
    for path in (sdk_lib / 'ddraw.lib', sdk_lib / 'coredll.lib', corelibc):
        if not path.is_file():
            raise ValueError(f'Missing CE SDK input {path}')
    output = args.output.resolve()
    build_root = (ROOT / 'build').resolve()
    if output == build_root or not output.is_relative_to(build_root):
        raise ValueError('Use a new directory below build/')
    output.mkdir(parents=True, exist_ok=False)

    results = {}
    for probe, (filename, _) in PROBES.items():
        source = ROOT / 'src/ce/experiments' / filename
        obj = output / f'{probe}.obj'
        exe = output / f'i30-{probe}-sdk-probe.exe'
        subprocess.run([compiler, '/nologo', '/c', '/O2', '/MT', '/GS-', '/GR-', '/QRarch4T',
                        '/QRinterwork-return', '/D_WIN32_WCE=0x600', '/DUNDER_CE=600',
                        '/DARMV4I', '/D_ARM_', '/DARM', '/DTHUMBSUPPORT', '/DUNICODE', '/D_UNICODE',
                        f'/I{sdk_include}', f'/I{common_include}', f'/I{ce / "include"}',
                        f'/Fo{obj}', source], check=True, cwd=output)
        libs = [sdk_lib / 'coredll.lib', corelibc]
        if probe == 'ddraw':
            libs.append(sdk_lib / 'ddraw.lib')
        subprocess.run([linker, '/nologo', '/SUBSYSTEM:WINDOWSCE,6.00', '/ENTRY:WinMainCRTStartup',
                        '/BASE:0x10000', '/INCREMENTAL:NO', '/NODEFAULTLIB', f'/OUT:{exe}', obj, *libs],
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
    inspect_mode = modes.add_parser('inspect')
    inspect_mode.add_argument('probe', choices=PROBES)
    inspect_mode.add_argument('exe', type=Path)
    args = parser.parse_args()
    try:
        result = build(args) if args.mode == 'build' else audit(args.exe, args.probe, args.rom_evidence)
    except (OSError, ValueError, KeyError, pefile.PEFormatError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
