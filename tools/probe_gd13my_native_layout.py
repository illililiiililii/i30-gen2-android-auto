"""Build the isolated native layout / shot-directory experiment from 0e72c4f."""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into, unpack_from
from uuid import UUID

from refine_gd13my_hmi_faces import feature, MAIN
from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, MAIN_CAPTIONS, MAIN_CONTROLS, MAIN_SHOT, NAV,
    app_files, index_layout, repack, validate_output_scope,
)
from retheme_gd13my_native_layout import ART_IDS, POSITIONS, replace_bitmaps, source_bitmap

SEALED = ('4aba348b225232b66342fe75262f0f1205b59694d4e48966f1467f8c1ce899f7',
          'd2adf83fb6e7d90c5fd21e83013c72d6a89f524ceda30ebb62efd29eabf90549')
# Keep the route-dependent pair in the same native slot.
SLOTS = {1: (24, 86), 15: (24, 86), 2: (280, 86), 5: (536, 86),
         4: (24, 228), 31: (280, 228), 3: (536, 228)}
SIZE = (240, 124)


def menu(data, slots=SLOTS):
    result = bytearray(data)
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*MAIN_SHOT)[0]
    shot = index_layout(data)[3][MAIN_SHOT]
    matte = source_bitmap(data, 973)
    replacements = {}
    for offset, (reference, _) in MAIN_CONTROLS.items():
        event = reference[-1]
        if event not in slots:
            continue
        col, row = POSITIONS[event]
        if unpack_from('<5H', shot, offset+12) != (30+388*col, 88+93*row, 352, 84, event):
            raise ValueError('Unexpected sealed control')
        x, y = slots[event]
        w, h = SIZE
        pack_into('<4H', result, start+offset+12, x, y, w, h)
        for state, ids in enumerate(ART_IDS[col, row]):
            tile = feature(matte.crop((x,y,x+w,y+h)), (0,0,w,h), 18, MAIN[col,row],
                           (w//2,35), 39, state, light_press=True)
            replacements.update(dict.fromkeys(ids, tile))
    seen = set()
    for i in range(len(shot)-60):
        if shot[i:i+3] == bytes((9,60,0)):
            caption = shot[i+52:i+60].decode('utf-16le', errors='replace')
            if caption in MAIN_CAPTIONS:
                # Caption alignment belongs to the native controller.
                left = {'1625': 53, '1627': 59}.get(caption, 67)
                right = {'1625': 195, '1627': 181}.get(caption, 171)
                pack_into('<4I', result, start+i+7, left, 63, right, 110)
                seen.add(caption)
    if seen != MAIN_CAPTIONS:
        raise ValueError('Incomplete caption set')
    return replace_bitmaps(bytes(result), replacements, resize_owners=(MAIN_SHOT,))


def relocated_system_page(data):
    directory, count, bitmaps, records = index_layout(data)
    start = unpack_from('<I', data, 20)[0]
    entry = 44 + 20*46
    clone = bytearray(records[46])
    for offset, old_x, event, new_y in ((0xd30,46,2,124), (0xc5b,455,3,263)):
        if unpack_from('<5H', clone, offset) != (old_x,216,298,108,event):
            raise ValueError('Unexpected system page controls')
        pack_into('<2H', clone, offset, 251, new_y)
    header = bytearray(data[:directory])
    unused = UUID('d17d5b16-fcc0-4e5e-8c77-36141e865e30').bytes_le
    if unused in data:
        raise ValueError('Directory GUID collision')
    header[entry:entry+16] = unused
    pack_into('<I', header, 32, len(records)+1)
    header.extend(data[entry:entry+16] + pack('<I', bitmaps-start))
    pack_into('<4H2I', header, 12, 44,len(records)+1,directory+20,count,start+20,bitmaps+20+len(clone))
    result = bytes(header) + data[directory:bitmaps] + clone + data[bitmaps:]
    ix, n, base, shots = index_layout(result)
    if shots != records + [bytes(clone)] or result[base:] != data[bitmaps:] or n != count:
        raise ValueError('Relocation damaged native resources')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--probe-directory', action='store_true')
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    parts = tuple((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in parts) != SEALED:
        raise ValueError('Expected sealed 0e72c4f candidate')
    nav = dict(app_files(*parts))[NAV]
    changed = menu(nav)
    if args.probe_directory:
        changed = relocated_system_page(changed)
    package = repack(*parts, {NAV: changed})
    target.mkdir(parents=True, exist_ok=False)
    for name, part in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(part)
    print('NAV delta', len(changed)-len(nav), 'APP delta', len(package[1])-len(parts[1]))


if __name__ == '__main__':
    main()
