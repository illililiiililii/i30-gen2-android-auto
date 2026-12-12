"""Recheck five consecutive normal restores on the held RC2 FAT32 control."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from audit_gd13my_oem_app import audit
from build_gd13my_app_archive import ARCHIVE_NAMES, stock_members
from verify_gd13my_oem_media import disk_partition_ranges, installer_stage_passed, read_update_journal
from verify_gd13my_rc28_geometry import ROM_SHA, check_ranges, layout, replay, verify


def check_delta(previous, writes, delta):
    """A compact successor must represent exactly this pass over its predecessor."""
    if any(key not in writes or writes[key] != data for key, data in delta.items()):
        raise ValueError('Unexpected or incorrect delta sector')
    if any(key not in delta and previous.get(key) != data for key, data in writes.items()):
        raise ValueError('Successor omitted a changed sector')


def verify_chain(control, run, media, stock):
    if verify(control, run)['candidate'] != 'RC2':
        raise ValueError('Expected RC2 installation and normal restore')
    stock_members(*[(stock / name).read_bytes() for name in ARCHIVE_NAMES])
    with control.open('rb') as src, media.open('rb') as full:
        parts = disk_partition_ranges(src.read(512))
        if parts != disk_partition_ranges(full.read(512)):
            raise ValueError('Partition ranges differ between the control and its backing media')
        src.seek(5120 * 512)
        metadata = bytearray(src.read((4608 * 2 + 1) * 512))
    evidence = sha256()
    seeds, image, journals, results = 0, {}, [], {}
    stages = ['fresh-prepare', 'apply', 'rollback-prepare', 'rollback-apply', 'cold-chain1']
    for n in range(2, 6):
        stages.extend((f'chain{n}-prepare', f'chain{n}-apply', f'cold-chain{n}'))
    for stage in stages:
        folder = run / stage
        raw = (folder / 'report.json').read_bytes()
        report = json.loads(raw)
        counts = check_ranges(report['overlay_lba_ranges'], parts, stage)
        writes = report['media']['write_outcomes']
        if (report['rom_sha256'] != ROM_SHA or report['update_seed_sectors'] != seeds
                or report['stop'] != 'guest_stopped' or report['disk_write_errors']
                or [dict(p, overlay_sectors=counts[p['index']]) for p in parts] != report['internal_partitions']
                or not writes.get('completed') or writes != dict.fromkeys(('started', 'completed'), writes['completed'])):
            raise ValueError(f'Unexpected writes, predecessor or incomplete guest at {stage}')
        journal = folder / 'writes.bin'
        evidence.update(sha256(raw).digest())
        evidence.update(sha256((folder / 'oem.serial.log').read_bytes()).digest())
        evidence.update(bytes.fromhex(replay(folder, report['overlay_lba_ranges'], metadata)))
        cold = stage.startswith('cold-')
        apply = stage.endswith('apply')
        if cold:
            if report['usb_storage'] is not None or not report['stock_menu'].get('menu_rendered'):
                raise ValueError(f'No USB-free menu at {stage}')
        elif not installer_stage_passed('applied' if apply else 'prepared', report):
            raise ValueError(f'Incomplete OEM stage at {stage}')
        elif apply:
            trace = report['native_installer']
            required = {'manifest_crc_parent', 'app_header_md5_ok', 'app_normal_format_test'}
            if (not required <= trace.keys() or
                    {'app_force_format_call', 'app_normal_format_enabled', 'app_format_helper'} & trace.keys()):
                raise ValueError(f'Unexpected format or integrity path at {stage}')
        elif not report['ui_commands'] or report['staged_usb']['files_verified'] != 44:
            raise ValueError(f'Missing menu or medium verification at {stage}')
        records = read_update_journal(journal, parts)
        if apply and stage.startswith('chain'):
            journal = folder / 'delta.bin'
            delta = read_update_journal(journal, parts)
            check_delta(image, records, delta)
            evidence.update(sha256(journal.read_bytes()).digest())
            records = delta
        image.update(records)
        seeds += len(records)
        journals.append(journal)
        row = dict(counts=counts, **layout(metadata))
        if cold:
            state = audit(media, control, stock, journals)
            if state['app_members'] != 119 or state['fat_views_verified'] != 2 or not state['fats_equal']:
                raise ValueError(f'Invalid restored APP at {stage}')
            row['stock_after_boot'] = state
        results[stage] = row
    if evidence.hexdigest() != '3c33932e6e5c89b95c5e60b811e3f089b77d38bb2adf13fccdb7a8f2cf04c1b8':
        raise ValueError('The held RC2 restore chain or its evidence changed')
    return dict(evidence_sha256=evidence.hexdigest(), partitions=parts, stages=results,
                scope='Normal OEM restore only, synthetic FAT32. Forced recovery and hardware unverified.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('control', 'run', 'media', 'stock'):
        parser.add_argument(name, type=Path)
    print(json.dumps(verify_chain(**vars(parser.parse_args())), indent=2))
