"""Build the GD13MY Windows CE USB client, settings, and native navigation module."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
import pefile

from build_ce_minimal import IMAGE_BASE, PAGE, align, import_assembly, native_sections, pe_image
from inspect_ce_pe import inspect, rom_exports
from inspect_firmware import ROOT

DRIVER_API = ('CreateEventW', 'GetLastError', 'EventModify', 'CloseHandle', 'WaitForSingleObject', 'GetTickCount', 'Sleep',
              'OutputDebugStringW')
TLS_API = ('CreateFileW', 'ReadFile', 'LocalAlloc', 'LocalFree',
           'CeGenRandom', 'GetSystemTimeAsFileTime', 'GetFileAttributesW')
VIDEO_API = ('FindWindowW', 'GetForegroundWindow', 'GetDC', 'ReleaseDC', 'StretchDIBits',
             'GetProcessHeap', 'HeapAlloc', 'HeapFree', 'GetDCEx', 'GetClipBox',
             'GetWindow', 'IsWindowVisible', 'GetWindowLongW', 'GetClientRect', 'SendMessageTimeout')
FIELD_DIAG_API = ('GetIdleTime', 'GlobalMemoryStatus', 'SetFilePointer', 'WriteFile')
WAVE_PLAYBACK_API = ('waveOutOpen', 'waveOutPrepareHeader', 'waveOutWrite', 'waveOutReset',
                     'waveOutUnprepareHeader', 'waveOutClose', 'InterlockedCompareExchange', 'InterlockedExchange')
WAVE_CAPTURE_API = ('waveInOpen', 'waveInPrepareHeader', 'waveInAddBuffer', 'waveInStart',
                    'waveInReset', 'waveInUnprepareHeader', 'waveInClose')
SESSION_API = ('GetFileAttributesW', 'RegCreateKeyExW', 'RegSetValueExW', 'RegCloseKey', 'RegDeleteKeyW',
               'CreateEventW', 'GetLastError', 'EventModify', 'CloseHandle', 'WaitForSingleObject',
               'WaitForMultipleObjects', 'OutputDebugStringW', 'Sleep')
UI_API = ('CreateSolidBrush', 'CreateFontIndirectW', 'SelectObject', 'DeleteObject', 'FillRect',
          'DrawTextW', 'SetBkMode', 'SetTextColor')
SETTINGS_API = (*UI_API, 'GetFileAttributesW', 'RegCreateKeyExW', 'RegSetValueExW', 'RegCloseKey', 'RegDeleteKeyW',
                'CreateEventW', 'GetLastError', 'EventModify', 'CloseHandle', 'WaitForSingleObject',
                'WaitForMultipleObjects', 'OutputDebugStringW', 'ExitThread', 'CreateFileW', 'ReadFile', 'DeleteFileW',
                'GetModuleHandleW', 'GetDlgItem', 'SendMessageW', 'SetWindowPos', 'EndDialog',
                'DialogBoxIndirectParamW', 'GetCommandLineW', 'SetSystemTime',
                'InvalidateRect', 'ValidateRect', 'GetDCEx', 'ReleaseDC',
                'GetForegroundWindow', 'FindWindowW', 'PostMessageW', 'GetWindowLongW', 'SetWindowLongW',
                'SetTimer', 'CreateThread', 'GetTickCount', 'Sleep')
NATIVE_API = (*SESSION_API, *UI_API, 'GetProcessHeap', 'HeapAlloc', 'HeapFree', 'CreateThread',
              'GetWindow', 'GetParent', 'IsWindow', 'IsWindowVisible', 'GetWindowLongW', 'SetWindowLongW',
              'GetClientRect', 'ClientToScreen', 'ScreenToClient', 'WindowFromPoint', 'GetWindowThreadProcessId', 'SetWindowPos',
              'RegisterClassW', 'GetClassInfoW', 'GetStockObject', 'DefWindowProcW', 'CreateWindowExW',
              'DestroyWindow', 'FindWindowW', 'SendMessageW', 'SetTimer', 'KillTimer',
              'InterlockedIncrement', 'InterlockedDecrement', 'InterlockedExchange', 'InterlockedCompareExchange',
              'InvalidateRect', 'ValidateRect', 'GetDCEx', 'ReleaseDC', 'DeleteFileW', 'GetTickCount')
DRIVER = 'i30usb.dll'
NAVIGATION_MODULE = 'i30nav.dll'

# Experimental code generation presets. The baseline preserves the existing
# ARMv4T/ARM/-Os guest modules and the decoder's decoder-specific -O2 override.
CODEGEN_FLAGS = {
    'armv4t-os': (('-march=armv4t', '-marm', '-Os'), ('-O2',)),
    'armv4t-o2': (('-march=armv4t', '-marm', '-O2'), ()),
    'armv4t-o3': (('-march=armv4t', '-marm', '-O3'), ()),
    'cortex-a8-o2': (('-mcpu=cortex-a8', '-marm', '-mword-relocations', '-O2'), ()),
    'cortex-a8-o3': (('-mcpu=cortex-a8', '-marm', '-mword-relocations', '-O3'), ()),
    # Experimental only: WinCE/Unicorn execution of NEON is not validated as a
    # deployment target. softfp keeps the existing integer-only calling ABI.
    'cortex-a8-neon-o3': (('-mcpu=cortex-a8', '-marm', '-mfpu=neon', '-mfloat-abi=softfp',
                           '-mword-relocations', '-O3'), ()),
}


def export_directory(rva, target, entries):
    module = target.encode('ascii') + b'\0'
    count = len(entries)
    functions, names, ordinals, strings = (rva + offset for offset in (40, 40 + 4 * count,
                                                                       40 + 8 * count, 40 + 10 * count))
    base = struct.pack('<IIHH7I', 0, 0, 0, 0, strings, 1, count, count, functions, names, ordinals)
    text = bytearray(module)
    offsets = []
    for name in entries:
        offsets.append(strings + len(text))
        text += name.encode('ascii') + b'\0'
    return (base + struct.pack(f'<{count}I', *entries.values()) + struct.pack(f'<{count}I', *offsets) +
            struct.pack(f'<{count}H', *range(count)) + text)


def dll_sections(path, sections, target, names):
    pages = defaultdict(list)
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        symbols = elf.get_section_by_name('.symtab')
        entries = {name: symbols.get_symbol_by_name(name)[0]['st_value'] - IMAGE_BASE for name in sorted(names)}
        for section in elf.iter_sections():
            if section['sh_type'] != 'SHT_REL':
                continue
            relocated = elf.get_section(section['sh_info'])
            if relocated.name == '.idata':
                continue  # This builder emits import RVAs and ordinals there.
            if relocated.name not in {kind for kind, _, _ in sections}:
                continue
            data = relocated.data()
            for reloc in section.iter_relocations():
                kind = reloc['r_info_type']
                if kind in (1, 3, 10, 28, 29, 30, 40, 42, 44, 47, 48):
                    continue  # PC-relative branches; Thumb MOVW/MOVT is not used by these -marm builds.
                if kind not in (2, 43):
                    raise ValueError(f'Unrecognized ARM relocation {kind}')
                va = reloc['r_offset']
                offset = va - relocated['sh_addr']
                if kind == 2:
                    addend, = struct.unpack_from('<I', data, offset)
                else:  # R_ARM_MOVW_ABS_NC; R_ARM_MOVT_ABS is skipped as its high half.
                    low, high = struct.unpack_from('<II', data, offset)
                    addend = ((((high >> 4) & 0xf000) | (high & 0xfff)) << 16) | \
                        ((low >> 4) & 0xf000) | (low & 0xfff)
                # Linkers may place a zero-length marker at the end of a section.
                if not any(start <= addend - IMAGE_BASE <= start + len(content)
                           for _, start, content in sections):
                    symbol = symbols.get_symbol(reloc['r_info_sym']).name
                    layout = [(name, hex(start), hex(len(content))) for name, start, content in sections]
                    raise ValueError(f'Absolute relocation target outside the PE image: {addend:#x} '
                                     f'({relocated.name} at {va:#x}, symbol {symbol}, sections {layout})')
                rva = va - IMAGE_BASE
                base_type = 0x3000 if kind == 2 else 0x5000
                pages[rva & -PAGE].append(base_type | (rva % PAGE))
    if not pages:
        raise ValueError(f'{target} has no base relocations')
    reloc_bytes = bytearray()
    for page, items in sorted(pages.items()):
        if len(items) % 2:
            items.append(0)
        reloc_bytes.extend(struct.pack('<II', page, 8 + len(items) * 2))
        reloc_bytes.extend(struct.pack(f'<{len(items)}H', *items))
    start = max(align(rva + len(data), PAGE) for _, rva, data in sections)
    exported = export_directory(start, target, entries)
    return [*sections, ('.edata', start, exported), ('.reloc', align(start + len(exported), PAGE), reloc_bytes)]


FAST_COPY_CALL = '    memcpy(fill, ref, center);\n'
FAST_COPY_BODY = '''    if (center >= 4 && !((u32)ref & 3) && !((u32)fill & 3))
    {
        u32 words = (u32)center >> 2;
        while (words--)
        {
            *(u32*)fill = *(const u32*)ref;
            fill += 4;
            ref += 4;
        }
        center &= 3;
    }
    while (center--)
        *fill++ = *ref++;
'''


def prepare_h264_fast_copy(source, work):
    """Copy the h264bsd source tree and specialize only FillRow1's memcpy."""
    root = work / 'h264_fast_source'
    shutil.copytree(source, root)
    target = root / 'h264bsd_reconstruct.c'
    text = target.read_text(encoding='utf-8')
    if text.count(FAST_COPY_CALL) != 1:
        raise ValueError('Unexpected h264bsd FillRow1 source; fast-copy patch not applied')
    target.write_text(text.replace(FAST_COPY_CALL, FAST_COPY_BODY), encoding='utf-8')
    return root


def prepare_h264_neon_chroma(source, work):
    """Add one interior-case dispatch to the local h264bsd build copy."""
    root = work / 'h264_neon_source'
    target = root / 'h264bsd_reconstruct.c'
    relative = target.name
    text = (source / relative).read_text(encoding='utf-8')
    marker = 'void h264bsdInterpolateChromaHorVer('
    split = text.split(marker)
    if len(split) != 2:
        raise ValueError('Unexpected h264bsd diagonal chroma function')
    prelude, body = split
    edge = '    if ((x0 < 0) || ((u32)x0+chromaPartWidth+1 > width) ||'
    if body.split('static void PredictChroma(', 1)[0].count(edge) != 1:
        raise ValueError('Unexpected h264bsd diagonal chroma bounds check')
    dispatch = '''    if (chromaPartWidth == 8 && (chromaPartHeight == 4 || chromaPartHeight == 8) &&
        xFrac && yFrac && x0 >= 0 && y0 >= 0 &&
        (u32)x0 + 8 < width && (u32)y0 + chromaPartHeight < height)
    {
        i30_h264_chroma8_neon(ref + (u32)y0 * width + (u32)x0, predPartChroma, width,
            width * height, chromaPartHeight, xFrac, yFrac);
        return;
    }

'''
    prototype = 'void i30_h264_chroma8_neon(const u8 *, u8 *, unsigned, unsigned, unsigned, unsigned, unsigned);\n\n'
    shutil.copytree(source, root)
    target.write_text(prelude + prototype + marker + body.replace(edge, dispatch + edge, 1), encoding='utf-8')
    return root


def build_library(compiler, source, work, options, name, extra, run_tool):
    units = sorted(source.rglob('*.c'))
    if not units:
        raise ValueError(f'{name} source tree is empty')
    archiver = compiler.with_name(compiler.name.replace('gcc', 'ar'))

    def compile_unit(unit):
        filename = '_'.join(unit.relative_to(source).parts)
        target = work / (name + '_' + filename + '.o')
        run_tool([compiler, *options, '-Wno-error', *extra, '-ffunction-sections', '-fdata-sections',
                  '-c', unit, '-o', target])
        return target.name

    with ThreadPoolExecutor(max_workers=4) as workers:
        objects = list(workers.map(compile_unit, units))
    archive = work / (name + '.a')
    run_tool([archiver, 'rcs', archive.name, *objects])
    return archive


def build_bearssl(compiler, source, work, options, run_tool):
    if not (source / 'inc/bearssl.h').is_file() or not (source / 'LICENSE.txt').is_file():
        raise ValueError('Expected extracted BearSSL release with headers and license')
    platform = ('-DBR_USE_UNIX_TIME=0', '-DBR_USE_WIN32_TIME=0', '-DBR_USE_URANDOM=0', '-DBR_USE_WIN32_RAND=0')
    return build_library(compiler, source / 'src', work, options, 'bearssl',
                         (f'-I{source / "inc"}', f'-I{source / "src"}', *platform), run_tool)


def inset_defines(name, value):
    """Turn a TOP,BOTTOM,LEFT,RIGHT experiment value into compile-time macros."""
    if value is None:
        return ()
    try:
        edges = [int(part, 0) for part in value.split(',')]
    except ValueError as error:
        raise ValueError(f'{name} must be four integers separated by commas') from error
    if len(edges) != 4 or any(edge < 0 or edge > 0xffffffff for edge in edges):
        raise ValueError(f'{name} must be four uint32 values TOP,BOTTOM,LEFT,RIGHT')
    return tuple(f'-DI30_UI_CONFIG_{name}_{key}={edge}U'
                 for key, edge in zip(('TOP', 'BOTTOM', 'LEFT', 'RIGHT'), edges))


def build(compiler, output, bearssl_source=None, h264_source=None, virtual_lcd_bench=False,
          video_format='bgra', codegen='armv4t-os', h264_profile=False, h264_fast_copy=False,
          aoa_model='Android Auto', aoa_version='1.0', aoa_manufacturer='i30 Research',
          ui_config_experiment=False, ui_config_discovery=False,
          ui_config_margins=None, ui_config_content=None, ui_config_stable=None,
          local_mtls_test=False, custom_peer_validation=None, custom_key_type='all', aa_diagnostics=False,
          night_sensor=False, audio_playback=False, audio_capture=False, neon_bgra=False,
          h264_neon_chroma=False, directdraw_output=False, video_decoder='h264bsd', neon_uyvy=False,
          neon_bgra_opt_in=False, runtime_acceleration=False, field_accel_detail=False,
          settings_only=False, rom_evidence=None, video_fast_poll=False, device_build=False, video_batch_read=False):
    if device_build and (aa_diagnostics or local_mtls_test or custom_peer_validation or virtual_lcd_bench or
                         field_accel_detail or video_fast_poll or video_batch_read or ui_config_experiment or ui_config_discovery or
                         h264_profile or h264_fast_copy or h264_neon_chroma or neon_bgra or
                         video_format != 'bgra' or video_decoder != 'h264bsd' or codegen != 'armv4t-os'):
        raise ValueError('Device builds must exclude bench-only options')
    if video_batch_read and not field_accel_detail:
        raise ValueError('Batch reads require field acceleration diagnostics')
    if video_fast_poll and not field_accel_detail:
        raise ValueError('Experimental video polling requires field acceleration diagnostics')
    if field_accel_detail and not runtime_acceleration:
        raise ValueError('Field acceleration counters require the selectable native video build')
    if runtime_acceleration and (neon_bgra or h264_neon_chroma):
        raise ValueError('Runtime acceleration cannot use an always-on NEON bench implementation')
    runtime_video = runtime_acceleration and not settings_only
    dsp_video = video_decoder == 'dsp' or runtime_video
    directdraw_output = directdraw_output or runtime_video
    neon_uyvy = neon_uyvy or runtime_video
    neon_bgra_opt_in = neon_bgra_opt_in or runtime_video
    if dsp_video and (virtual_lcd_bench or not h264_source or not bearssl_source):
        raise ValueError('The DSP experiment requires a native-window h264bsd fallback build')
    if neon_uyvy and not directdraw_output:
        raise ValueError('NEON UYVY requires the DirectDraw window path')
    if (neon_bgra or neon_bgra_opt_in or h264_neon_chroma) and (not h264_source or not bearssl_source):
        raise ValueError('The optional NEON build requires native video and BearSSL')
    if directdraw_output and (virtual_lcd_bench or not h264_source or not bearssl_source):
        raise ValueError('DirectDraw output requires a native-window build with h264bsd and BearSSL')
    source = ROOT / 'src/ce'
    exports = rom_exports(rom_evidence) if rom_evidence is not None else rom_exports()
    target_flags, decoder_flags = CODEGEN_FLAGS[codegen]
    options = (*target_flags, '-Wall', '-Wextra', '-Werror', '-ffreestanding', '-fshort-wchar',
               '-fno-stack-protector', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-nostdlib', '-static')
    report, artifacts = {}, {}
    if codegen.startswith('cortex-a8'):
        install = compiler.parent.parent
        libc, = install.glob('arm-none-eabi/lib/arm/v5te/softfp/libc.a')
        libgcc, = install.glob('lib/gcc/arm-none-eabi/*/arm/v5te/softfp/libgcc.a')
        link_libs = (libc, libgcc)
    else:
        link_libs = ('-lc', '-lgcc')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent.resolve(), prefix='i30-ce-usb-') as directory:
        work = Path(directory)
        environment = dict(os.environ, TEMP=directory, TMP=directory, TMPDIR=directory)

        def run_tool(command):
            subprocess.run(command, check=True, cwd=work, env=environment, timeout=45)

        def compile_neon(source_file, object_file):
            target = work / object_file
            run_tool([compiler, *options, '-march=armv7-a', '-mtune=cortex-a8', '-mfpu=neon',
                      '-mfloat-abi=softfp', '-fno-lto', '-O3', '-c', source_file, '-o', target])
            return target

        tls_library = build_bearssl(compiler, bearssl_source, work, options, run_tool) if bearssl_source is not None else None
        decoder = None
        if h264_source is not None:
            decoder_source = prepare_h264_fast_copy(h264_source / 'src', work) if h264_fast_copy else h264_source / 'src'
            if h264_neon_chroma:
                decoder_source = prepare_h264_neon_chroma(decoder_source, work)
            decoder_flags_extra = ('-finstrument-functions',) if h264_profile else ()
            decoder = build_library(compiler, decoder_source, work, options, 'h264',
                                    (f'-I{decoder_source}', *decoder_flags, *decoder_flags_extra), run_tool)
        settings_api = tuple(name for name in SETTINGS_API if not device_build or name != 'SetSystemTime')
        settings_target = ('i30aa.exe', 'ce_aa_usb_settings.c', settings_api, False)
        targets = (settings_target,) if settings_only else (
            (DRIVER, 'ce_aa_usb_client.c', DRIVER_API, True), settings_target,
            (NAVIGATION_MODULE, 'ce_aa_native_display.cpp', NATIVE_API, True))
        for target, unit, api, is_dll in targets:
            tls = target == DRIVER and tls_library is not None
            if runtime_acceleration and target == 'i30aa.exe':
                api = (*api, 'WriteFile', 'FlushFileBuffers')
            if tls:
                api = (*api, *TLS_API)
            video = tls and h264_source is not None
            if video:
                api = (*api, *VIDEO_API)
                if not virtual_lcd_bench:
                    api = (*api, *FIELD_DIAG_API)
                if neon_bgra_opt_in:
                    api = (*api, 'IsProcessorFeaturePresent')
                if dsp_video:
                    api = (*api, 'DeviceIoControl', 'SetLastError')
                if night_sensor:
                    api = (*api, 'GetLocalTime')
                if audio_playback:
                    api = (*api, *WAVE_PLAYBACK_API)
                if audio_capture:
                    api = (*api, *WAVE_CAPTURE_API)
                if directdraw_output:
                    api = (*api, 'SendMessageW')
            if directdraw_output and target == NAVIGATION_MODULE:
                api = (*api, 'LoadLibraryW', 'GetProcAddressW', 'FreeLibrary', 'GetClipBox')
                if neon_uyvy:
                    api = (*api, 'IsProcessorFeaturePresent')
            asm = work / 'imports.S'
            asm.write_text(import_assembly(exports, api), encoding='ascii')
            elf = work / (target + '.elf')
            units = [asm]
            if device_build:
                units.append('-DI30_DEVICE_BUILD')
            if runtime_acceleration and target != NAVIGATION_MODULE:
                units.append('-DI30_RUNTIME_ACCELERATION')
            if target == DRIVER:
                units.extend((f'-DI30_AOA_MANUFACTURER="{aoa_manufacturer}"',
                              f'-DI30_AOA_MODEL="{aoa_model}"', f'-DI30_AOA_VERSION="{aoa_version}"',
                              source / unit, source / 'aa_wire.c'))
            else:
                units.append(source / 'ce_aa_usb_session.c')
                if target == NAVIGATION_MODULE:
                    native = work / 'navigation.o'
                    native_flags = []
                    if directdraw_output:
                        native_flags.append('-DI30_CE_DDRAW_OUTPUT')
                    if dsp_video:
                        native_flags.append('-DI30_CE_DSP_VIDEO')
                    if neon_uyvy:
                        native_flags.append('-DI30_CE_NEON_UYVY')
                        units.append(compile_neon(source / 'ce_aa_uyvy_neon.c', 'uyvy-neon.o'))
                    run_tool([compiler, *options, *native_flags, '-fno-exceptions', '-fno-rtti',
                              '-c', source / unit, '-o', native])
                    units.extend((native, *(link_libs if dsp_video or neon_uyvy else link_libs[:1])))
                else:
                    units.append(source / unit)
            if tls:
                units.extend(('-DI30_NATIVE_TLS', f'-I{bearssl_source / "inc"}', source / 'ce_aa_tls.c'))
                if aa_diagnostics:
                    units.append('-DI30_AA_DIAGNOSTICS=1')
                if local_mtls_test:
                    units.extend(('-DUSE_EXTERNAL_TLS_CREDS=1', '-DI30_LOCAL_MTLS_TEST=1'))
                if custom_peer_validation:
                    policy = {'registered-key': 1, 'ca-chain': 2, 'extract-only': 3,
                              'accept-any': 4}[custom_peer_validation]
                    key_type = {'all': 0, 'rsa': 1, 'ecc': 2}[custom_key_type]
                    units.extend(('-DI30_CUSTOM_PEER_VALIDATION=1', f'-DI30_CUSTOM_PEER_POLICY={policy}U',
                                  f'-DI30_CUSTOM_KEY_TYPE={key_type}U'))
                if video:
                    units.extend(('-DI30_NATIVE_VIDEO', f'-I{h264_source / "src"}', source / 'ce_aa_video.c',
                                  source / 'ce_aa_projection.c', decoder))
                    if not virtual_lcd_bench:
                        units.extend(('-DI30_FIELD_DIAGNOSTICS', source / 'ce_aa_field_diag.c'))
                    if field_accel_detail:
                        units.append('-DI30_FIELD_ACCEL_DETAIL')
                        if video_fast_poll:
                            units.append('-DI30_VIDEO_FAST_POLL')
                        if video_batch_read:
                            units.append('-DI30_VIDEO_BATCH_READ')
                    if directdraw_output:
                        units.extend(('-DI30_CE_DDRAW_OUTPUT', '-DI30_VIDEO_UYVY_STAGING'))
                    if dsp_video:
                        units.extend(('-DI30_CE_DSP_VIDEO', source / 'experiments/ce_dsp_video.c'))
                    if neon_bgra or neon_bgra_opt_in:
                        units.extend(('-DI30_VIDEO_NEON_BGRA',
                                      compile_neon(source / 'ce_aa_bgra_neon.c', 'bgra-neon.o')))
                    if neon_bgra_opt_in:
                        units.append('-DI30_VIDEO_NEON_BGRA_OPT_IN')
                    if h264_neon_chroma:
                        units.append(compile_neon(source / 'experiments/h264_chroma_neon.c', 'chroma-neon.o'))
                    if night_sensor:
                        units.append('-DI30_PROJECTION_NIGHT_SENSOR=1')
                    if audio_playback:
                        units.extend(('-DI30_CE_WAVE_NATIVE=1', source / 'ce_wave.c'))
                    if audio_capture:
                        units.append('-DI30_CE_WAVE_CAPTURE=1')
                    if h264_profile:
                        units.append(source / 'ce_aa_profile.c')
                    if video_format == 'rgb565':
                        units.append('-DI30_VIDEO_RGB565')
                    if virtual_lcd_bench:
                        units.append('-DI30_VIRTUAL_LCD_BENCH')
                    if ui_config_experiment or ui_config_discovery:
                        units.append(source / 'ce_aa_uiconfig.c')
                        units.extend(inset_defines('MARGINS', ui_config_margins))
                        units.extend(inset_defines('CONTENT', ui_config_content))
                        units.extend(inset_defines('STABLE', ui_config_stable))
                    if ui_config_experiment:
                        units.append('-DI30_UI_CONFIG_EXPERIMENT')
                    if ui_config_discovery:
                        units.append('-DI30_UI_CONFIG_DISCOVERY')
                units.extend((tls_library, *link_libs))
            linker = f'-Wl,--emit-relocs,-T,{source / "ce_minimal.ld"}'
            keep_usb_entry = ('-Wl,--gc-sections,-u,USBDeviceAttach',) if video else ()
            link_dirs = ()
            if codegen.startswith('cortex-a8'):
                install = compiler.parent.parent
                candidates = (*install.glob('lib/gcc/arm-none-eabi/*/arm/v5te'),
                              install / 'arm-none-eabi/lib/arm/v5te')
                link_dirs = tuple(f'-L{path}' for path in candidates if path.is_dir())
            run_tool([compiler, *options, *link_dirs, linker, *keep_usb_entry, '-o', elf, *units])
            sections, entry, directory_rva, iat = native_sections(elf)
            if is_dll:
                names = ('USBDeviceAttach',) if target == DRIVER else (
                    'I30AutoStartProjection', 'I30RouteProjectionTouch', 'I30StockDisplayChanged', 'I30ToggleProjection')
                sections = dll_sections(elf, sections, target, names)
            image = pe_image(sections, entry, directory_rva, iat, api=api, dll=is_dll)
            exe = work / target
            exe.write_bytes(image)
            report[target] = inspect(exe, exports)
            report[target]['codegen'] = codegen
            if device_build:
                report[target]['device_build'] = True
            if local_mtls_test:
                report[target]['local_mtls_test'] = True
            if target == DRIVER:
                report[target]['aa_diagnostics'] = bool(aa_diagnostics)
            if directdraw_output and target in (DRIVER, NAVIGATION_MODULE):
                report[target]['directdraw_output'] = True
            if neon_uyvy and target == NAVIGATION_MODULE:
                report[target]['neon_uyvy'] = True
                with elf.open('rb') as linked:
                    pack = ELFFile(linked).get_section_by_name('.symtab').get_symbol_by_name('i30_neon_pack_uyvy')
                    report[target]['neon_uyvy_rva'] = pack[0]['st_value'] - IMAGE_BASE
            if custom_peer_validation:
                report[target]['custom_peer_validation'] = custom_peer_validation
                report[target]['custom_key_type'] = custom_key_type
            if target == DRIVER:
                report[target]['aoa_manufacturer'] = aoa_manufacturer
                report[target]['aoa_model'] = aoa_model
                report[target]['aoa_version'] = aoa_version
            if video:
                if dsp_video:
                    report[target]['video_decoder'] = 'experimental-vid1-with-h264bsd-fallback'
                report[target]['video_format'] = video_format
                report[target]['night_sensor'] = bool(night_sensor)
                report[target]['audio_playback'] = bool(audio_playback)
                report[target]['audio_capture'] = bool(audio_capture)
                if field_accel_detail:
                    report[target]['field_accel_detail'] = True
                    if video_fast_poll:
                        report[target]['video_fast_poll'] = True
                    if video_batch_read:
                        report[target]['video_batch_read'] = True
                report[target]['h264_fast_copy'] = h264_fast_copy
                report[target]['ui_config_experiment'] = bool(ui_config_experiment)
                report[target]['ui_config_discovery'] = bool(ui_config_discovery)
                if neon_bgra:
                    report[target]['neon_bgra_bench'] = True
                if neon_bgra_opt_in:
                    report[target]['neon_bgra_opt_in'] = True
                if h264_neon_chroma:
                    report[target]['h264_neon_chroma_bench'] = True
                sample_symbols = {'h264bsdDecode', 'h264bsdNextOutputPictureBGRA', 'i30_yuv420_bgra_neon',
                                  'h264bsdConvertToBGRA', 'i30_yuv420_to_rgb565', 'i30_video_push',
                                  '__cyg_profile_func_enter', '__cyg_profile_func_exit'}
                with elf.open('rb') as linked:
                    symbols = ELFFile(linked).get_section_by_name('.symtab')
                    entries = list(symbols.iter_symbols())
                    report[target]['video_profile_rvas'] = {
                        symbol.name: symbol['st_value'] - IMAGE_BASE for symbol in entries
                        if symbol.name in sample_symbols
                    }
                    report[target]['video_function_rvas'] = {
                        symbol.name: symbol['st_value'] - IMAGE_BASE for symbol in entries
                        if symbol.name and symbol['st_shndx'] != 'SHN_UNDEF'
                        and symbol.entry['st_info']['type'] == 'STT_FUNC'
                    }
                    report[target]['profile_hook_rvas'] = {
                        symbol.name: symbol['st_value'] - IMAGE_BASE for symbol in entries
                        if symbol.name in ('__cyg_profile_func_enter', '__cyg_profile_func_exit')
                    }
            if [entry['name'] for entry in report[target]['imports']] != list(api):
                raise ValueError('Unexpected CE imports')
            if is_dll:
                program = pefile.PE(data=bytes(image))
                if not program.is_dll() or not program.DIRECTORY_ENTRY_BASERELOC or [
                        symbol.name.decode('ascii') for symbol in program.DIRECTORY_ENTRY_EXPORT.symbols] != list(names):
                    raise ValueError(f'Invalid CE DLL exports for {target}')
                report[target]['exports'] = {symbol.name.decode('ascii'): hex(symbol.address)
                                             for symbol in program.DIRECTORY_ENTRY_EXPORT.symbols}
                if target == DRIVER:
                    report[target]['export'] = report[target]['exports']['USBDeviceAttach']
            report[target]['sha256'] = sha256(image).hexdigest()
            artifacts[target] = image
    output.mkdir(parents=True, exist_ok=False)
    for target, data in artifacts.items():
        (output / target).write_bytes(data)
    if bearssl_source is not None:
        (output / 'BearSSL-LICENSE.txt').write_bytes((bearssl_source / 'LICENSE.txt').read_bytes())
    if h264_source is not None:
        (output / 'h264bsd-LICENSE.md').write_bytes((h264_source / 'LICENSE.md').read_bytes())
    (output / 'abi.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--rom-exports', type=Path, help='Use a local GD13MY CE ROM export inventory')
    parser.add_argument('--device-build', action='store_true', help='Omit the PC clock helper and reject test flags')
    parser.add_argument('--settings-only', action='store_true', help='Build only the WinCE settings executable')
    parser.add_argument('--bearssl-source', type=Path, help='Include the native TLS stage from an extracted BearSSL release')
    parser.add_argument('--h264-source', type=Path, help='Include the guest video channel and decoder for an authorized surface')
    parser.add_argument('--virtual-lcd-bench', action='store_true', help='Use the LCD in an isolated virtual-phone test image')
    parser.add_argument('--directdraw-output', action='store_true',
                        help='Opt in to CE SDK DirectDraw through the native projection window')
    parser.add_argument('--video-decoder', choices=('h264bsd', 'dsp'), default='h264bsd',
                        help='Select h264bsd or opt into the experimental GD13MY VID1 decoder')
    parser.add_argument('--neon-uyvy', action='store_true',
                        help='Use NEON for I420-to-UYVY in the optional DirectDraw provider')
    parser.add_argument('--neon-bgra', action='store_true',
                        help='Use the Cortex-A8 NEON BGRA converter in an opt-in projection build')
    parser.add_argument('--neon-bgra-opt-in', action='store_true',
                        help='Enable NEON BGRA only with the DiskA3 marker and an OS feature check')
    parser.add_argument('--video-format', choices=('bgra', 'rgb565'), default='bgra',
                        help='Select the WinCE DIB color path; BGRA remains the validated fallback')
    parser.add_argument('--codegen', choices=tuple(CODEGEN_FLAGS), default='armv4t-os',
                        help='Compiler/architecture preset; non-baseline presets are experimental')
    parser.add_argument('--h264-profile', action='store_true',
                        help='Instrument h264bsd with -finstrument-functions for ARM fixture profiling')
    parser.add_argument('--h264-fast-copy', action='store_true',
                        help='Opt-in inline aligned memcpy specialization for h264bsd reference rows')
    parser.add_argument('--h264-neon-chroma', action='store_true',
                        help='Use experimental 8-wide NEON chroma interpolation in an opt-in projection build')
    parser.add_argument('--aoa-model', choices=('Android Auto', 'Android Open Automotive Protocol'),
                        default='Android Auto',
                        help='AOA model string; AARE v1.6.0 accepts both values; default preserves the stable identity')
    parser.add_argument('--aoa-version', choices=('1.0', '2.0'), default='1.0',
                        help='AOA version string; AARE v1.6.0 ignores it; 2.0 changes the Android default-app key')
    parser.add_argument('--aoa-manufacturer', default='i30 Research',
                        help='AOA manufacturer string; AARE v1.6.0 ignores it; changes the Android accessory identity')
    parser.add_argument('--ui-config-experiment', action='store_true',
                        help='Opt-in video-channel 0x8009 request and 0x800A reply handling')
    parser.add_argument('--ui-config-discovery', action='store_true',
                        help='Opt-in VideoConfiguration.ui_config in service discovery')
    parser.add_argument('--ui-config-margins', help='Margins TOP,BOTTOM,LEFT,RIGHT for the experiment')
    parser.add_argument('--ui-config-content', help='Content insets TOP,BOTTOM,LEFT,RIGHT for the experiment')
    parser.add_argument('--ui-config-stable', help='Stable insets TOP,BOTTOM,LEFT,RIGHT for the experiment')
    parser.add_argument('--local-mtls-test', action='store_true',
                        help='Opt-in isolated local mTLS profile; requires src/ce/tls_creds.h and appends a suffix to the output path')
    parser.add_argument('--custom-peer-validation',
                        choices=('registered-key', 'ca-chain', 'extract-only', 'accept-any'),
                        help='Opt-in custom peer-validation policy; requires --local-mtls-test and appends a separate output suffix')
    parser.add_argument('--custom-key-type', choices=('all', 'rsa', 'ecc'), default='all',
                        help='Restrict the registered-key table for type-mismatch tests')
    parser.add_argument('--aa-diagnostics', action='store_true',
                        help='Enable bounded Android Auto transport/TLS/AAP diagnostics in the CE USB DLL')
    parser.add_argument('--night-sensor', action='store_true',
                        help='Advertise the head unit’s clock-based day/night display mode as an AAP sensor')
    parser.add_argument('--audio-playback', action='store_true',
                        help='Advertise and handle a WinCE PCM media sink when its WaveOut format is available')
    parser.add_argument('--audio-capture', action='store_true',
                        help='Advertise a WaveIn microphone that opens on a projected voice request')
    parser.add_argument('--runtime-acceleration', action='store_true',
                        help='Build the stock settings selector and all optional video paths with software as the safe default')
    parser.add_argument('--video-batch-read', action='store_true',
                        help='Diagnostic only, aggregate known video-phase USB reads up to 4096 bytes')
    parser.add_argument('--video-fast-poll', action='store_true',
                        help='Diagnostic only: retry pending projection USB IN after 1 ms once')
    parser.add_argument('--field-accel-detail', action='store_true',
                        help='Build a separate diagnostic image with bounded acceleration counters')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.video_decoder == 'dsp' and (args.virtual_lcd_bench or not args.h264_source):
        parser.error('--video-decoder dsp requires --h264-source and a native window')
    if args.neon_uyvy and not args.directdraw_output:
        parser.error('--neon-uyvy requires --directdraw-output')
    if args.custom_peer_validation and not args.local_mtls_test:
        parser.error('--custom-peer-validation requires --local-mtls-test')
    if args.local_mtls_test:
        if not args.bearssl_source:
            parser.error('--local-mtls-test requires --bearssl-source')
        if not (ROOT / 'src/ce/tls_creds.h').is_file():
            parser.error('--local-mtls-test requires src/ce/tls_creds.h; copy src/ce/tls_creds.example.h and supply local Phase 3 credentials')
    if args.h264_source and (not args.bearssl_source or not (args.h264_source / 'src/h264bsd_decoder.h').is_file() or
                             not (args.h264_source / 'LICENSE.md').is_file()):
        parser.error('--h264-source needs an h264bsd source tree and --bearssl-source')
    if args.virtual_lcd_bench and not args.h264_source:
        parser.error('--virtual-lcd-bench requires --h264-source')
    if args.neon_bgra and args.neon_bgra_opt_in:
        parser.error('Choose forced NEON BGRA for a bench or runtime opt-in')
    if (args.neon_bgra or args.neon_bgra_opt_in or args.h264_neon_chroma) and not args.h264_source:
        parser.error('NEON requires --h264-source')
    if args.aa_diagnostics and (not args.h264_source or not args.bearssl_source):
        parser.error('--aa-diagnostics requires both --bearssl-source and --h264-source')
    if args.night_sensor and not args.h264_source:
        parser.error('--night-sensor requires --h264-source')
    if args.audio_playback and not args.h264_source:
        parser.error('--audio-playback requires --h264-source')
    if args.audio_capture and not args.audio_playback:
        parser.error('--audio-capture requires --audio-playback')
    if args.runtime_acceleration and ((not args.h264_source and not args.settings_only) or args.virtual_lcd_bench or
                                      args.neon_bgra or args.h264_neon_chroma):
        parser.error('--runtime-acceleration requires native h264bsd and runtime-gated NEON')
    if args.video_fast_poll and not args.field_accel_detail:
        parser.error('--video-fast-poll requires --field-accel-detail')
    if args.field_accel_detail and not args.runtime_acceleration:
        parser.error('--field-accel-detail requires --runtime-acceleration')
    try:
        manufacturer_bytes = args.aoa_manufacturer.encode('ascii')
    except UnicodeEncodeError:
        parser.error('--aoa-manufacturer must be ASCII')
    if len(manufacturer_bytes) > 35:
        parser.error('--aoa-manufacturer must fit the 36-byte AOA string buffer')
    output = args.output
    if args.video_decoder == 'dsp':
        output = output.with_name(f'{output.name}-dsp-experiment')
    if args.neon_uyvy:
        output = output.with_name(f'{output.name}-neon-uyvy')
    if args.neon_bgra:
        output = output.with_name(f'{output.name}-neon-bgra-bench')
    if args.h264_neon_chroma:
        output = output.with_name(f'{output.name}-neon-chroma-bench')
    if args.local_mtls_test:
        output = output.with_name(f'{output.name}-local-mtls-test')
    if args.custom_peer_validation:
        suffix = f'{output.name}-custom-{args.custom_peer_validation}'
        if args.custom_peer_validation == 'registered-key':
            suffix = f'{suffix}-{args.custom_key_type}'
        output = output.with_name(suffix)
    if args.field_accel_detail:
        output = output.with_name(f'{output.name}-field-diagnostic')
    if args.video_fast_poll:
        output = output.with_name(f'{output.name}-fast-poll')
    if args.video_batch_read:
        output = output.with_name(f'{output.name}-batch')
    report = build(args.compiler.resolve(strict=True), output,
                   args.bearssl_source.resolve(strict=True) if args.bearssl_source else None,
                   args.h264_source.resolve(strict=True) if args.h264_source else None, args.virtual_lcd_bench,
                   args.video_format, args.codegen, args.h264_profile, args.h264_fast_copy,
                   aoa_model=args.aoa_model, aoa_version=args.aoa_version,
                   aoa_manufacturer=args.aoa_manufacturer,
                   ui_config_experiment=args.ui_config_experiment,
                   ui_config_discovery=args.ui_config_discovery,
                   ui_config_margins=args.ui_config_margins,
                   ui_config_content=args.ui_config_content,
                   ui_config_stable=args.ui_config_stable,
                   local_mtls_test=args.local_mtls_test,
                   custom_peer_validation=args.custom_peer_validation,
                   custom_key_type=args.custom_key_type, aa_diagnostics=args.aa_diagnostics,
                   night_sensor=args.night_sensor, audio_playback=args.audio_playback,
                   audio_capture=args.audio_capture, neon_bgra=args.neon_bgra,
                   h264_neon_chroma=args.h264_neon_chroma, directdraw_output=args.directdraw_output,
                   video_decoder=args.video_decoder, neon_uyvy=args.neon_uyvy,
                   neon_bgra_opt_in=args.neon_bgra_opt_in, runtime_acceleration=args.runtime_acceleration,
                   settings_only=args.settings_only, rom_evidence=args.rom_exports,
                   field_accel_detail=args.field_accel_detail, video_fast_poll=args.video_fast_poll,
                   video_batch_read=args.video_batch_read, device_build=args.device_build)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
