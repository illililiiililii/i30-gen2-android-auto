"""Build a diagnostic-only CE ARM recovery media reader, never an installer."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from posixpath import normpath
import subprocess
from tempfile import TemporaryDirectory
from zlib import crc32

from build_ce_minimal import import_assembly, native_sections, pe_image
from extract_spd import read_members
from inspect_ce_pe import ROOT, inspect, rom_exports

PIN = 'a20699142efc22b8765c793bcd1ed49ee49bccbfa5ea7e5824705e0319fa7fcc'
MODEL = 'GD13MY.KOR.SOP.00.061'
API = ('CreateFileW', 'GetFileSize', 'ReadFile', 'SetFilePointer', 'CloseHandle',
       'FindFirstFileW', 'FindNextFileW', 'FindClose', 'GetLastError',
       'GetProcessHeap', 'HeapAlloc', 'HeapFree', 'OutputDebugStringW', 'Sleep', 'ExitThread')


def array(data):
    return '{' + ','.join(map(str, data)) + '}'


def constants(manifest, tree):
    raw = manifest.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('Untrusted recovery manifest')
    files = json.loads(raw)['files']

    def checked(name):
        data = (tree / name).read_bytes()
        if files[name] != dict(bytes=len(data), sha256=sha256(data).hexdigest()):
            raise ValueError('Untrusted build input: ' + name)
        return data

    # Compile the pinned OEM metadata, never parse untrusted media paths on CE.
    whole, blocks = {}, {}
    version = checked('i30_2013.ver').decode('ascii').splitlines()
    if version[0].split('|')[2] != MODEL or checked('model.bin').splitlines()[0] != MODEL.encode():
        raise ValueError('Model mismatch')
    for line in version[1:]:
        location, name, _, crc, size, _ = line.split('|')
        key = '/'.join((*location.lower().split('\\')[1:], name.lower()))
        if int(size) != files[key]['bytes'] or key in whole:
            raise ValueError(key)
        whole[key] = int(crc) & 0xffffffff
    for prefix in ('', 'gd13my/'):
        expected, body = checked(prefix + 'install.crc').split(b'\n', 1)
        if crc32(body) != int(expected, 16):
            raise ValueError('OEM CRC')
        for line in body.decode('ascii').splitlines():
            name, size, *values = line.split('\t')
            key = normpath('/' + prefix + name.lower().replace('\\', '/')).lstrip('/')
            values = [int(x, 16) for x in values if x]
            if (files[key]['bytes'] != int(size) or len(values) != (int(size) + 33554431) // 33554432
                    or blocks.setdefault(key, values) != values):
                raise ValueError(key)

    header = checked('app.hdr')
    payload = checked('app.spd.000')
    offsets, members = [], 0
    for *_, chunks in read_members(header, payload):
        members += 1
        offsets.extend(int(c['header_md5_offset'], 16) for c in chunks)
    if (members, len(offsets), len(files)) != (119, 122, 57):
        raise ValueError('Unexpected archive')
    # Freeze the actual 57 rows from the ARM PE tested in full2. Re-sorting
    # equal-length files from a Python set previously varied with the hash seed.
    names = """
        model.bin app.hdr app.spd.000 install.exe
        gd13my/acc.spd.000 gd14my/acc.spd.000 gd/acc.spd.000 acc.spd.000
        install.md5 gd13my/model.bin gd/model.bin gd14my/model.bin
        gd/micom.hdr micom.hdr gd14my/micom.hdr gd13my/micom.hdr
        acc.hdr gd14my/acc.hdr gd/acc.hdr gd13my/acc.hdr
        gd13my/bsp.hdr bsp.hdr gd14my/bsp.hdr gd/bsp.hdr
        gd13my/install.crc gd14my/install.crc gd/install.crc install.crc
        i30_2013.ver gd13my/install.ini gd/install.ini gd14my/install.ini
        install.ini tfat16.exe avnrecovery.exe gd13my/app.hdr
        gd14my/app.hdr gd/app.hdr common/map.hdr gd13my/micom.spd.000
        micom.spd.000 gd/micom.spd.000 gd14my/micom.spd.000 gd14my/bkgnd.bmp
        bkgnd.bmp gd/bkgnd.bmp gd13my/bkgnd.bmp gd14my/bsp.spd.000
        bsp.spd.000 gd13my/bsp.spd.000 gd/bsp.spd.000 gd13my/app.spd.000
        gd14my/app.spd.000 gd/app.spd.000 common/map.spd.002 common/map.spd.000
        common/map.spd.001
    """.split()
    if len(names) != len(files) or set(names) != files.keys():
        raise ValueError("Unrecognized inventory")
    lines = ['static const unsigned offsets[] = ' + array(offsets) + ';',
             'static const unsigned char installer_md5[] = ' + array(checked('install.md5')) + ';',
             'static const File files[] = {']
    for key in names:
        data = files[key]
        path = json.dumps(key.replace('/', '\\'))
        lines.append(f'{{L{path},{data["bytes"]},{array(bytes.fromhex(data["sha256"]))},'
                     f'{int(key in whole)},{whole.get(key, 0)}U,{int(key in blocks)},'
                     f'{array(blocks.get(key) or [0])}}},')
    lines.append('};')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('manifest', 'tree', 'bearssl', 'zlib', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--gcc', type=Path)
    parser.add_argument('--rom', type=Path)
    parser.add_argument('--host', action='store_true', help='Use cl in a desktop VS developer prompt')
    parser.add_argument('--manual-inventory', action='store_true',
                        help='Separate PC experiment, nested data only, always exits HOLD')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    b, z = args.bearssl.resolve(), args.zlib.resolve()
    ce = ROOT / 'src/ce'
    sources = [ce / 'experiments/ce_recovery_reader.c', b / 'src/hash/md5.c', b / 'src/hash/sha2small.c']
    sources += [b / f'src/codec/{op}32{order}.c' for op in ('enc', 'dec') for order in ('le', 'be')]
    sources += [z / (name + '.c') for name in ('inflate', 'inffast', 'inftrees', 'adler32', 'zutil')]
    target = 'inventory' if args.manual_inventory else 'reader'
    exe = args.output.resolve() / (('host-' if args.host else 'ce-') + target + '.exe')
    api = tuple(name for name in API if not (args.manual_inventory and name == 'Sleep'))
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        (tmp / 'trusted.h').write_text(constants(args.manifest, args.tree), encoding='ascii')
        flags = ['-DZ_SOLO', '-DNO_GZIP', *['-I' + str(p) for p in (tmp, ce, z, b / 'inc', b / 'src')]]
        if args.manual_inventory:
            flags.append('-DGD13MY_MANUAL_INVENTORY')
        if args.host:
            subprocess.run(['cl', '/nologo', '/O2', '/DHOST_TEST', *flags, *sources, f'/Fe:{exe}'],
                           cwd=tmp, check=True)
            return
        exports = rom_exports(args.rom)
        asm, elf = tmp / 'api.S', tmp / 'reader.elf'
        asm.write_text(import_assembly(exports, api), encoding='ascii')
        subprocess.run([args.gcc.resolve(), '-march=armv4t', '-marm', '-O2', '-ffreestanding',
                        '-fshort-wchar', '-ffunction-sections', '-fdata-sections', '-nostdlib',
                        '-static', f'-Wl,--gc-sections,-T,{ce / "ce_minimal.ld"}', *flags, *sources,
                        asm, '-lc', '-lgcc', '-o', elf], cwd=tmp, check=True)
        exe.write_bytes(pe_image(*native_sections(elf), api=api))
        report = inspect(exe, exports)
        if [i['name'] for i in report['imports']] != list(api):
            raise ValueError('Unexpected imports')
        report['sha256'] = sha256(exe.read_bytes()).hexdigest()
        (args.output / 'abi.json').write_text(json.dumps(report, indent=2), encoding='ascii')


if __name__ == '__main__':
    main()
