"""Prepare and recheck local GD13MY HOLD media without writing to a device."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from pyfatfs.PyFatFS import PyFatBytesIOFS

from build_gd13my_bench_metadata import derive, verify_inventory
from gd13my_shell_recovery_usb import PROBE_NAME, STOCK_FILES, shell_probe_usb, usb_partition_offset


GIB = 1 << 30
INSTALL_FILES = ('i30_2013.ver', 'APP.hdr', 'APP.spd.000', 'install.ini', 'install.crc')
# Exact routing files from the native TFAT16 shell-recovery run.
RECOVERY_OVERRIDES = {
    '/i30_2013.ver': (2217, 'f0a8e8e5ad2e12b70c2a8fb1fb30147a90c40f421456702c1aafcda09ab631b0'),
    '/install.ini': (2497, 'a433cacf6273bdd26af2dd1aff22ebd821b73d35f8c217f600ba615db0b9c3de'),
    '/install.crc': (1107, '66a1881b46d58bf9a37a3930d7aeb228e2e2f201a78c7cce7916bc5f95a629cb'),
}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def host_files(tree):
    if not tree.is_dir():
        raise ValueError(f'Media directory is unavailable: {tree}')
    files = {}
    for source in sorted(tree.rglob('*')):
        if source.is_symlink() or getattr(source, 'is_junction', lambda: False)():
            raise ValueError(f'Media contains a link: {source}')
        if source.is_file():
            relative = source.relative_to(tree).as_posix()
            key = relative.casefold()
            if key in files:
                raise ValueError(f'Case-insensitive duplicate on media: {relative}')
            files[key] = source
    return files


def inventory(tree):
    return {key: {'bytes': path.stat().st_size, 'sha256': digest(path)}
            for key, path in host_files(tree).items()}


def verify_copy(tree, expected):
    actual = inventory(tree)
    if actual != expected:
        changed = sorted(key for key in actual.keys() | expected.keys() if actual.get(key) != expected.get(key))
        raise ValueError('Media contents differ: ' + ', '.join(changed))
    return len(actual)


def copy_stream(stream, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as output:
        shutil.copyfileobj(stream, output, 1 << 20)


def recovery_expected(stock):
    expected = dict(stock)
    for path, row in stock.items():
        if path.startswith('gd13my/'):
            expected[path.split('/', 1)[1]] = row
    for path, (size, value) in RECOVERY_OVERRIDES.items():
        for key in ([path[1:]] if path == '/i30_2013.ver' else [path[1:], 'gd13my' + path]):
            expected[key] = {'bytes': size, 'sha256': value}
    return expected


def stage_recovery(usb, stock, rescue, compiler, scratch):
    with rescue.open('rb') as source:
        offset = usb_partition_offset(source)
        fixture, probe = shell_probe_usb(source, compiler, scratch)
        expected = recovery_expected(stock)
        with PyFatBytesIOFS(fixture, offset=offset, preserve_case=True) as fs:
            paths = list(fs.walk.files('/'))
            actual_keys = {name.lstrip('/').casefold() for name in paths}
            if len(paths) != len(actual_keys) or actual_keys != expected.keys() | {PROBE_NAME[1:].casefold()}:
                raise ValueError('Recovery fixture differs from the known OEM file layout')
            for name in paths:
                relative = PurePosixPath(name.lstrip('/'))
                if any(part in ('.', '..') or ':' in part or '\\' in part for part in relative.parts):
                    raise ValueError(f'Invalid recovery media path: {name}')
                if name.casefold() == PROBE_NAME.casefold():
                    expected[PROBE_NAME[1:].casefold()] = {
                        'bytes': fs.getsize(name), 'sha256': probe['sha256'],
                    }
                with fs.openbin(name, 'r') as stream:
                    copy_stream(stream, usb.joinpath(*relative.parts))
    return expected


def stage_install(usb, official, stock, candidate, scratch):
    expected = dict(stock)
    sources = host_files(official)
    for name in INSTALL_FILES:
        key = name.casefold() if name == 'i30_2013.ver' else 'gd13my/' + name.casefold()
        source = candidate / name
        expected[key] = {'bytes': source.stat().st_size, 'sha256': digest(source)}
        sources[key] = source
    metadata = derive(official, candidate)
    if any((candidate / name).read_bytes() != content for name, content in metadata.items()):
        raise ValueError('Candidate media metadata differs from the deterministic APP-only inventory')
    verify_inventory(official, candidate, metadata)
    # The ROM-audited OEM ARM code validates the archive and sees APP as the
    # only selected component. The original installer and MD5 stay on media.
    audit = scratch / 'oem-gate.json'
    with audit.open('xb') as output:
        subprocess.run([
            sys.executable, str(Path(__file__).with_name('verify_gd13my_oem_gate.py')),
            '--source', str(official), '--candidate', str(candidate),
            '--candidate-manifest', str(candidate / 'install.crc'),
        ], stdout=output, check=True)
    for key, source in sources.items():
        relative = host_path_for_install(key, source, official)
        with source.open('rb') as stream:
            copy_stream(stream, usb / relative)
    return expected


def host_path_for_install(key, source, official):
    if source.is_relative_to(official):
        return source.relative_to(official)
    return Path('GD13MY') / source.name if key.startswith('gd13my/') else Path(source.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for name in ('install', 'recovery'):
        mode = modes.add_parser(name)
        mode.add_argument('official', type=Path)
        mode.add_argument('output', type=Path, help='New local directory, with the HOLD manifest outside USB/')
        if name == 'install':
            mode.add_argument('candidate', type=Path)
        else:
            mode.add_argument('rescue_image', type=Path)
            mode.add_argument('compiler', type=Path)
    check = modes.add_parser('check')
    check.add_argument('manifest', type=Path)
    check.add_argument('usb_directory', type=Path)
    args = parser.parse_args()
    if args.mode == 'check':
        expected = json.loads(args.manifest.read_bytes())['files']
        print(json.dumps({'files_verified': verify_copy(args.usb_directory, expected)}))
        return

    official = args.official.resolve(strict=True)
    target = args.output.resolve()
    if target.exists() or target.is_relative_to(official):
        parser.error('Stage into a new directory outside the official source tree')
    stock = inventory(official)
    if len(stock) != 44 or any(stock.get(key[1:], {}).get('sha256') != sha
                               for key, sha in STOCK_FILES.items()):
        raise ValueError('Expected the original GD13MY OEM update tree')
    expected_bytes = sum(row['bytes'] for row in stock.values())
    if args.mode == 'recovery':
        expected_bytes += sum(row['bytes'] for key, row in stock.items() if key.startswith('gd13my/'))
    else:
        args.candidate = args.candidate.resolve(strict=True)
        if target.is_relative_to(args.candidate):
            parser.error('Stage outside the candidate source tree')
        expected_bytes += sum((args.candidate / name).stat().st_size for name in INSTALL_FILES)
    reserve = 8 * GIB if target.drive.casefold() == 'd:' else 0
    if shutil.disk_usage(target.parent).free < expected_bytes + reserve + 16 * 1024 * 1024:
        raise ValueError('Insufficient local space for staging while preserving the disk reserve')

    with TemporaryDirectory(dir=target.parent) as staging:
        work = Path(staging)
        bundle = work / 'bundle'
        usb = bundle / 'USB'
        usb.mkdir(parents=True)
        if args.mode == 'install':
            expected = stage_install(usb, official, stock, args.candidate, work)
            (work / 'oem-gate.json').replace(bundle / 'oem-gate.json')
        else:
            expected = stage_recovery(usb, stock, args.rescue_image, args.compiler.resolve(strict=True), work)
        count = verify_copy(usb, expected)
        manifest = {'model': 'GD13MY.KOR.SOP.00.061', 'mode': args.mode,
                    'installation_status': 'HOLD', 'files': expected}
        (bundle / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        bundle.rename(target)
    print(json.dumps({'mode': args.mode, 'files_verified': count, 'installation_status': 'HOLD'}))


if __name__ == '__main__':
    main()
