"""Read an existing renew-27 or stock tree without formatting or mounting it."""
from hashlib import sha256, md5
import json
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT
from posixpath import normpath
from zlib import crc32

PINS = {'415da32ccf7e80b815ac47b9237838fc0cd8101fd131e94eee8eb91e1145c130': 'renew-27',
        '817f8e727c245fa673c2cb896b5576301b090d39e9d445adf6c946ed5c591838': 'stock'}
BLOCK = 32 * 1024 * 1024


def listed_paths(root, expected):
    """Match the two-level OEM tree, reporting any Windows volume metadata."""
    paths = {}
    skipped = []
    directories = {name.split('/')[0] for name in expected if '/' in name}
    for parent in [root, *(root / name for name in sorted(directories))]:
        seen = set()
        for path in parent.iterdir():
            name = path.name.casefold()
            if name in seen or getattr(path.lstat(), 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT or path.is_symlink():
                raise ValueError('Ambiguous or redirected media entry')
            seen.add(name)
            if parent == root and name in directories and path.is_dir():
                continue
            if parent == root and name == 'system volume information' and path.is_dir():
                skipped.append(path.name)
                continue
            key = path.relative_to(root).as_posix().casefold()
            if key not in expected or not path.is_file():
                raise ValueError('Unexpected entry on normal media')
            paths[key] = path
    if paths.keys() != expected.keys():
        raise ValueError('Missing normal media file')
    return paths, skipped


def verify(root, manifest):
    raw = manifest.read_bytes()
    role = PINS.get(sha256(raw).hexdigest())
    if not role:
        raise ValueError('Unknown normal media manifest')
    files = json.loads(raw)['files']
    paths, skipped = listed_paths(root, files)
    values, metadata = {}, {}
    for key, expected in files.items():
        digest, whole, blocks, size = sha256(), 0, [], 0
        small = key.endswith(('.ver', '.crc', '.md5', 'model.bin', 'install.exe'))
        with paths[key].open('rb') as stream:
            while data := stream.read(BLOCK):
                size += len(data)
                if size > expected['bytes']:
                    raise ValueError(f'Oversized file {key}')
                digest.update(data)
                whole = crc32(data, whole)
                blocks.append(crc32(data))
                if small:
                    metadata[key] = data
        if dict(bytes=size, sha256=digest.hexdigest()) != expected:
            raise ValueError(f'Length or hash mismatch {key}')
        values[key] = size, whole, blocks
    version = metadata['i30_2013.ver'].decode('ascii').splitlines()
    model = version[0].split('|')[2]
    if model != 'GD13MY.KOR.SOP.00.061' or metadata['gd13my/model.bin'].splitlines()[0] != model.encode():
        raise ValueError('Unexpected model')
    for row in version[1:]:
        location, name, _, crc, size, _ = row.split('|')
        key = '/'.join((*location.casefold().split('\\')[1:], name.casefold()))
        if values[key][:2] != (int(size), int(crc) & 0xffffffff):
            raise ValueError(f'Version mismatch {key}')
    count = 0
    for path, content in metadata.items():
        if not path.endswith('/install.crc'):
            continue
        expected_crc, body = content.split(b'\n', 1)
        if int(expected_crc, 16) != crc32(body):
            raise ValueError(f'CRC manifest mismatch {path}')
        for row in body.decode('ascii').splitlines():
            name, length, *checks = row.split('\t')
            key = normpath(path.split('/')[0] + '/' + name.replace('\\', '/')).casefold()
            size, _, blocks = values[key]
            if size != int(length) or blocks != [int(v, 16) for v in checks if v]:
                raise ValueError(f'Block CRC mismatch {key}')
        count += 1
    if count != 3 or md5(metadata['install.exe']).digest() != metadata['install.md5']:
        raise ValueError('Missing CRC manifest or wrong installer MD5')
    return dict(role=role, expected_files=len(files), version_rows=len(version)-1,
                crc_manifests=count, installer_md5=True, excluded_directories=skipped)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.manifest)))
