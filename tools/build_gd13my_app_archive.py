"""Repack only the audited .061 APP archive for GD13MY bench verification."""

import argparse
from hashlib import md5, sha256
import json
from pathlib import Path
import ssl
import struct
import zlib

from build_gd13my_aa_lab import (AV_PATH, NAVI_PATH, NATIVE_PROJECTION_PATH, NATIVE_SETTINGS_PATH,
                                NATIVE_USB_PATH, STARTUP_PATH, read_ce_app)
from build_gd13my_diska import ROOT, SOURCE, app_files
from extract_spd import MAX_MEMBER, read_members
from patch_gd13my_settings import STOCK_HASHES, verify_stock
from patch_gd13my_display import DISPLAY_HASHES, verify_stock_display
from patch_gd13my_startup import verify_stock_startup

ARCHIVE_NAMES = ('APP.hdr', 'APP.spd.000')
DDRAW_PATH = NAVI_PATH + 'i30ddraw.dll'
INACTIVE_DDRAW_PATH = NAVI_PATH + 'i30ddraw.bak'
PROTECTED_PACKAGE_ROLES = ('X-Loader', 'EBOOT', 'CE kernel/BSP', 'MICOM', 'MBR/partition table',
                           'MAP', 'ACC', 'stock recovery area')
ARCHIVE_HASHES = (
    '1aaac7c063ce65b480bb67a05e49838aefd0af2026609216efc1b8aa86438bf7',
    '491ddb63c33d7c83a954a3d3e4096053837f9c85415ed440187bb81578938d61',
)
NAVI_DIR, NEXT_DIR = 0x1c58, 0x22b8


def descriptor(data, offset, compressed_size):
    return md5(data).digest() + struct.pack('<4I', 0, offset, len(data), compressed_size)


def display_pe_identity(data):
    if len(data) < 0x40:
        raise ValueError('Invalid stock display PE')
    header, = struct.unpack_from('<I', data, 0x3c)
    if data[:2] != b'MZ' or data[header:header + 4] != b'PE\0\0' or header + 94 > len(data):
        raise ValueError('Invalid stock display PE')
    return (data[header + 4:header + 6], data[header + 22:header + 26],
            data[header + 72:header + 76], data[header + 92:header + 94])


def stock_members(header, payload):
    if tuple(sha256(data).hexdigest() for data in (header, payload)) != ARCHIVE_HASHES:
        raise ValueError('Expected the original GD13MY Korean .061 APP archive')
    return dict(app_files(header, payload))


def repack(header, payload, patch_dir, launcher, *, usb_client=None, startup_patch=None,
           native_projection=None, stock_display=None, ddraw_provider=None, client_identity=None,
           gdi_default=False):
    stock_files = stock_members(header, payload)
    if (native_projection is None) != (stock_display is None) or native_projection is not None and usb_client is None:
        raise ValueError('Native projection requires both the USB driver and the OEM display patches')
    if ddraw_provider is not None and native_projection is None:
        raise ValueError('The DirectDraw provider requires the native projection build')
    if gdi_default and ddraw_provider is None:
        raise ValueError('The GDI-default profile requires the optional DirectDraw provider')
    patches = {NAVI_PATH + name: (patch_dir / name).read_bytes() for name in STOCK_HASHES}
    additions = {NATIVE_SETTINGS_PATH: launcher}
    if usb_client is not None:
        additions[NATIVE_USB_PATH] = usb_client
    if native_projection is not None:
        additions[NATIVE_PROJECTION_PATH] = native_projection
    if ddraw_provider is not None:
        additions[INACTIVE_DDRAW_PATH if gdi_default else DDRAW_PATH] = ddraw_provider
    if client_identity is not None:
        if usb_client is None:
            raise ValueError('A head-unit identity requires the native USB client')
        names = ('i30-aare-client.pem', 'i30-aare-client-key.pem')
        cert, key = (client_identity / name for name in names)
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_cert_chain(cert, key, password=b'')
        for name, path in zip(names, (cert, key)):
            additions[NAVI_PATH + name] = path.read_bytes()
    for name in STOCK_HASHES:
        verify_stock(name, stock_files['/Application/NAVI/' + name])
    if startup_patch is not None:
        if usb_client is None:
            raise ValueError('The startup patch requires the native USB settings app')
        verify_stock_startup(stock_files[STARTUP_PATH])
        patches[STARTUP_PATH] = startup_patch
    if stock_display is not None:
        for name in DISPLAY_HASHES:
            path = AV_PATH + name
            verify_stock_display(name, stock_files[path])
            patch = (stock_display / name).read_bytes()
            if display_pe_identity(patch) != display_pe_identity(stock_files[path]):
                raise ValueError(f'Patched display module changed the OEM PE identity: {name}')
            patches[path] = patch
    return assemble(header, payload, stock_files, patches, additions)


def assemble(header, payload, stock_files, patches, additions):
    if patches.keys() - stock_files.keys() or additions.keys() & stock_files.keys():
        raise ValueError('APP changes do not match the original member paths')
    new_header = bytearray(header)
    new_payload = bytearray()
    directory_size, directory_entries_size, count = struct.unpack_from('<3I', header, NAVI_DIR)
    if NAVI_DIR + directory_size != NEXT_DIR or count != 22:
        raise ValueError('Unexpected stock NAVI directory')
    unpacked = 0
    extra = None
    for path, (_, _, original, entry, records) in zip(stock_files, read_members(header, payload), strict=True):
        name_address = int(entry['name_offset'], 16)
        changed = path in patches
        content = patches.get(path, original)
        unpacked += len(content)
        if changed:
            struct.pack_into('<I', new_header, name_address - 8, len(content))
        begin = 0
        for i, record in enumerate(records):
            end = len(content) if i == len(records) - 1 else begin + record['bytes']
            data = content[begin:end]
            if not data or len(data) > MAX_MEMBER:
                raise ValueError('Patched APP member does not fit its stock chunk layout')
            prior = int(record['offset'], 16)
            stream = zlib.compress(data, 9) if changed else payload[prior:prior + record['packed_bytes']]
            address = int(record['header_md5_offset'], 16)
            new_header[address:address + 32] = descriptor(data, len(new_payload), len(stream))
            new_payload.extend(stream)
            begin = end
        if int(records[-1]['header_md5_offset'], 16) + 32 == NEXT_DIR:
            extra = bytearray()
            for path, data in additions.items():
                stream = zlib.compress(data, 9)
                name = (Path(path).name + '\0').encode('utf-16-le')
                name += bytes((-len(name)) % 4)
                extra.extend(struct.pack('<I4B', len(data), 1, 0, 0, len(name) // 2) + name
                             + descriptor(data, len(new_payload), len(stream)))
                new_payload.extend(stream)
                unpacked += len(data)
    if extra is None:
        raise ValueError('Missing end of the stock NAVI archive directory')
    new_header[NEXT_DIR:NEXT_DIR] = extra
    struct.pack_into('<3I', new_header, NAVI_DIR,
                     directory_size + len(extra), directory_entries_size + len(extra), count + len(additions))
    total, = struct.unpack_from('<I', header, 0x104)
    struct.pack_into('<I', new_header, 0x24, len(new_header))
    struct.pack_into('<I', new_header, 0x104, total + len(additions))
    struct.pack_into('<I', new_header, 0x110, unpacked)
    struct.pack_into('<I', new_header, 0x118, len(new_payload))
    new_header[0x28:0x38] = md5(new_header[0x38:]).digest()

    expected = stock_files.copy()
    expected.update(patches)
    expected.update(additions)
    if dict(app_files(new_header, new_payload)) != expected:
        raise ValueError('Repacked archive did not round-trip to the expected filesystem')
    return new_header, new_payload


def validate_output_scope(output):
    """Keep this APP-only repacker's artifacts under the disposable build tree."""
    root = ROOT.resolve()
    target = Path(output).resolve()
    build_root = (root / 'build').resolve()
    if target == build_root or not target.is_relative_to(build_root):
        raise ValueError('APP archive output must be a new directory below repository build/')
    if target.exists():
        raise FileExistsError(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('patch_dir', type=Path)
    parser.add_argument('launcher', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--usb-client', type=Path)
    parser.add_argument('--startup-patch', type=Path)
    parser.add_argument('--native-projection', type=Path)
    parser.add_argument('--stock-display', type=Path)
    parser.add_argument('--stock', type=Path, default=SOURCE, help='Directory holding the audited .061 APP pair')
    parser.add_argument('--ddraw-provider', type=Path, help='Audited CE6 DirectDraw output DLL')
    parser.add_argument('--gdi-default', action='store_true',
                        help='Keep the optional provider under an inactive filename in the local APP')
    parser.add_argument('--client-identity', type=Path,
                        help='Include the local head-unit PEM pair in the private bench APP')
    args = parser.parse_args()
    output = validate_output_scope(args.output)
    header, payload = ((args.stock / name).read_bytes() for name in ARCHIVE_NAMES)
    driver = read_ce_app(args.usb_client, dll=True) if args.usb_client else None
    startup = args.startup_patch.read_bytes() if args.startup_patch else None
    provider = None
    if args.ddraw_provider:
        from build_ce_sdk_probes import ROM_EVIDENCE, audit

        provider = read_ce_app(args.ddraw_provider, dll=True)
        if sha256(provider).hexdigest() != audit(args.ddraw_provider, 'ddraw-output', ROM_EVIDENCE)['sha256']:
            raise ValueError('DirectDraw provider changed during the ROM import audit')
    rebuilt = repack(header, payload, args.patch_dir, read_ce_app(args.launcher), usb_client=driver,
                     startup_patch=startup,
                     native_projection=read_ce_app(args.native_projection, dll=True) if args.native_projection else None,
                     stock_display=args.stock_display, ddraw_provider=provider, client_identity=args.client_identity,
                     gdi_default=args.gdi_default)
    output.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, rebuilt):
        (output / name).write_bytes(content)
    if {path.name for path in output.iterdir()} != set(ARCHIVE_NAMES):
        raise ValueError('APP archive package contains an unexpected non-APP artifact')
    report = {'purpose': 'APP archive bench inspection', 'files': {
        name: sha256(content).hexdigest() for name, content in zip(ARCHIVE_NAMES, rebuilt)
    }, 'package_scope': 'APP archive only; not a complete or flashable firmware package',
        'protected_roles_not_emitted': list(PROTECTED_PACKAGE_ROLES),
        'changed_stock_files': list(STOCK_HASHES), 'added': NATIVE_SETTINGS_PATH}
    if driver is not None:
        report['usb_client'] = NATIVE_USB_PATH
    if startup is not None:
        report['changed_stock_files'].append(STARTUP_PATH)
    if args.native_projection is not None:
        report['native_projection'] = NATIVE_PROJECTION_PATH
        report['changed_stock_files'].extend(AV_PATH + name for name in DISPLAY_HASHES)
    if args.ddraw_provider:
        report['ddraw_provider'] = INACTIVE_DDRAW_PATH if args.gdi_default else DDRAW_PATH
    if args.client_identity:
        report['contains_client_private_key'] = True
    (output / 'scope.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
