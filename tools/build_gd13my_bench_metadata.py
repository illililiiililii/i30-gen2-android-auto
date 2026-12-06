"""Derive .061 APP-only bench metadata against the full official media inventory."""

import argparse
import hashlib
from pathlib import Path
from zlib import crc32

from build_gd13my_app_archive import ARCHIVE_NAMES, validate_output_scope
from verify_gd13my_app import read_archive


def reference(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'Unexpected .061 reference: {path}')
    return data


def derive(source, archive):
    model = source / 'GD13MY'
    ini = reference(model / 'install.ini', '6d1e4a7ab827b00d9ddb4daa39a9348265996d3bba37c4a172c920db83c01f68')
    manifest = reference(model / 'install.crc', 'c7bfc0af14380a7bdf75a8c00b122732e046f5b578f59ff5bbe37250c555eae1')
    version = reference(source / 'i30_2013.ver', '0c7015aa0ee9295f7fb5c08a85c6465be9157387f074af2506e03e714233f6a9')
    sums, _ = read_archive(archive)
    sizes = {name.encode(): (sums[name]['bytes'], int(sums[name]['crc32'], 16)) for name in ARCHIVE_NAMES}
    section = b''
    lines = []
    for line in ini.splitlines(keepends=True):
        if line.startswith(b'['):
            section = line.strip()
        if line.startswith(b'format=') or (line.startswith(b'install=') and section != b'[app]'):
            line = line.replace(b'=1', b'=0', 1)
        lines.append(line)
    ini = b''.join(lines)
    sizes[b'install.ini'] = len(ini), crc32(ini)
    rows = []
    for line in manifest.split(b'\r\n')[1:]:
        name = line.split(b'\t')[0]
        if name in sizes:
            size, checksum = sizes[name]
            if size > 32 * 1024 * 1024:
                raise ValueError('Multi-block APP archives require per-block CRCs')
            line = b'%s\t%d\t%08x' % (name, size, checksum)
        rows.append(line)
    body = b'\r\n'.join(rows)
    manifest = b'%08x\r\n' % crc32(body) + body
    sizes[b'install.crc'] = len(manifest), crc32(manifest)
    rows = []
    for line in version.split(b'\n'):
        fields = line.split(b'|')
        if fields[0] == b'i30_2013\\GD13MY' and fields[1] in sizes:
            size, checksum = sizes[fields[1]]
            signed = checksum if checksum < 2**31 else checksum - 2**32
            fields[3:5] = str(signed).encode(), str(size).encode()
        rows.append(b'|'.join(fields))
    return {'install.ini': ini, 'install.crc': manifest, 'i30_2013.ver': b'\n'.join(rows)}


def verify_inventory(source, archive, metadata):
    """Check both OEM inventories against the virtual overlay, including the shared map volumes."""
    version = metadata['i30_2013.ver'].decode('ascii').splitlines()
    official_version = (source / 'i30_2013.ver').read_text(encoding='ascii').splitlines()
    rows = [line.split('|') for line in version[1:]]
    official_rows = [line.split('|') for line in official_version[1:]]
    if (version[:1] != official_version[:1] or any(len(row) != 6 for row in rows)
            or [row[:3] + row[5:] for row in rows] != [row[:3] + row[5:] for row in official_rows]):
        raise ValueError('Version inventory entries do not match the original .061 list')

    header, body = metadata['install.crc'].split(b'\n', 1)
    if crc32(body) != int(header, 16):
        raise ValueError('Invalid install.crc body checksum')
    model_rows = [line.split('\t') for line in body.decode('ascii').splitlines()]
    original_manifest = (source / 'GD13MY' / 'install.crc').read_text(encoding='ascii').splitlines()[1:]
    if [row[0] for row in model_rows] != [line.split('\t', 1)[0] for line in original_manifest]:
        raise ValueError('Model inventory entries do not match the original .061 list')

    block_checks = {}
    for location, name, _, crc, size, _ in rows:
        parts = location.split('\\')
        path = source.joinpath(*parts[1:], name)
        is_model = parts[1:] == ['GD13MY']
        if is_model and name in metadata:
            data = metadata[name]
            length, checksum, blocks = len(data), crc32(data), [crc32(data)]
        else:
            content = archive / name if is_model and name in ARCHIVE_NAMES else path
            length, checksum, blocks = 0, 0, []
            with content.open('rb') as stream:
                while block := stream.read(32 * 1024 * 1024):
                    length += len(block)
                    checksum = crc32(block, checksum)
                    blocks.append(crc32(block))
        if length != int(size) or checksum != int(crc) % 2**32:
            raise ValueError(f'Version inventory mismatch: {path}')
        block_checks[path.resolve()] = length, blocks
    for name, size, *crcs in model_rows:
        if block_checks[(source / 'GD13MY' / name).resolve()] != (int(size), [int(c, 16) for c in crcs if c]):
            raise ValueError(f'Model inventory mismatch: {name}')
    if hashlib.md5((source / 'install.exe').read_bytes()).digest() != (source / 'install.md5').read_bytes():
        raise ValueError('Installer MD5 mismatch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    files = derive(args.source, args.archive)
    verify_inventory(args.source, args.archive, files)
    target.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (target / name).write_bytes(data)
