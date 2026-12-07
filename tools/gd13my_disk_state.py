"""Store virtual DiskA and DiskA3 writes without changing either image."""

from contextlib import closing, contextmanager
from hashlib import sha256
import sqlite3
from struct import unpack_from

from gd13my_mmio import ReadOnlyHsMmc


def partition_identity(card, entry):
    sector_size = ReadOnlyHsMmc.SECTOR
    start, count = unpack_from('<II', entry, 8)
    if entry[4] != 0x0c or not start or not count or card.first_lba + start + count > card.sectors:
        raise ValueError('Persistent state requires a complete GD13MY FAT32 partition')
    digest = sha256(entry)
    card.image.seek(start * sector_size)
    remaining = count * sector_size
    while remaining:
        data = card.image.read(min(remaining, 4 * 1024 * 1024))
        if not data:
            raise ValueError('The GD13MY image ended while computing its identity')
        digest.update(data)
        remaining -= len(data)
    first = card.first_lba + start
    return f'{first}:{count}:{digest.hexdigest()}', first, first + count


def disk_partitions(card):
    card.image.seek(0)
    mbr = card.image.read(ReadOnlyHsMmc.SECTOR)
    if len(mbr) != ReadOnlyHsMmc.SECTOR or mbr[510:] != b'\x55\xaa':
        raise ValueError('Persistent state requires the GD13MY DiskA FAT32 partition')
    app = partition_identity(card, mbr[446:462])
    settings = mbr[478:494]
    if not any(settings):
        return (app,)
    map_start, map_count = unpack_from('<II', mbr, 470)
    settings_start, = unpack_from('<I', settings, 8)
    if settings_start < max(app[2] - card.first_lba, map_start + map_count):
        raise ValueError('DiskA3 overlaps another GD13MY partition')
    return app, partition_identity(card, settings)


@contextmanager
def persistent_diska(path, card):
    partitions = disk_partitions(card)
    identities = {identity for identity, _, _ in partitions}

    def in_partitions(lba, allowed):
        return any(first <= lba < end for _, first, end in allowed)

    try:
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
            # Hold the write reservation for the run. A second emulator cannot overwrite it.
            db.execute('BEGIN IMMEDIATE')
            tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not tables:
                db.execute('CREATE TABLE disk (identity TEXT PRIMARY KEY)')
                db.execute('CREATE TABLE sectors (lba INTEGER PRIMARY KEY, data BLOB NOT NULL)')
            elif tables != {'disk', 'sectors'}:
                raise ValueError('The saved DiskA state is for a different image')
            recorded = {identity for identity, in db.execute('SELECT identity FROM disk')}
            if tables and recorded not in (identities, {partitions[0][0]}):
                raise ValueError('The saved DiskA state is for a different image')
            saved_partitions = tuple(part for part in partitions if part[0] in recorded)
            saved = dict(db.execute('SELECT lba, data FROM sectors'))
            if any(not in_partitions(lba, saved_partitions) or
                   not isinstance(data, bytes) or len(data) != ReadOnlyHsMmc.SECTOR
                   for lba, data in saved.items()):
                raise ValueError('The saved DiskA state contains invalid sectors')
            db.executemany('INSERT INTO disk VALUES (?)', ((identity,) for identity in identities - recorded))
            card.overlay.update(saved)
            yield len(saved)
            changes = ((lba, data) for lba, data in card.overlay.items()
                       if in_partitions(lba, partitions) and saved.get(lba) != data)
            db.executemany('INSERT OR REPLACE INTO sectors VALUES (?, ?)', changes)
            db.commit()
    except sqlite3.Error as error:
        raise ValueError(f'Could not open or save DiskA state {path}: {error}') from error
