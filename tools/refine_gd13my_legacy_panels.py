"""Apply the approved .061 bitmap surfaces to the direction, scale, and Mozen UI."""

import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import zlib

from PIL import Image, ImageDraw

from build_gd13my_diska import app_files
from reflow_gd13my_map import BUTTON_COLORS
from retheme_gd13my_gcf import index_layout, repack
from retheme_gd13my_native_layout import bitmap_words, decode, panel, replace_bitmaps, source_bitmap


DISABLED = {1050, 1053, 1056, 1059, 1062, 1065, 1068, 1071, 1074, 1077, 1081, 1084}
SELECTED = {1048, 1051, 1054, 1058, 1061, 1064, 1067, 1070, 1073, 1076, 1080, 1083, 1088}
GLYPHS = range(1049, 1087)


def control_face(source, number):
    width, height = source.size
    state = 2 if number in DISABLED else 1 if number in SELECTED else 0
    face = Image.new('RGB', source.size, (12, 24, 37))
    panel(face, (2, 2, width - 2, height - 2), 7, *BUTTON_COLORS[state])
    if number not in GLYPHS:
        return face

    # The native symbols share the original matte. Preserve white and colored
    # marks from the center while replacing the matte and bezel.
    ink = source.crop((5, 5, width - 5, height - 5))
    mask = Image.new('L', ink.size)
    cutoff = 54 if state == 2 else 73
    mask.putdata([max(0, min(255, (max(pixel) - cutoff) * 12)) for pixel in ink.get_flattened_data()])
    face.paste(ink, (5, 5), mask)
    return face


def refresh_panels(data):
    index, _, _, shots = index_layout(data)
    changes = {}
    for number in (*range(1047, 1079), *range(1080, 1089)):
        guid = data[index + 20 * number:index + 20 * number + 16]
        owners = {i for i, shot in enumerate(shots) if guid in shot}
        if not owners or not owners <= {63, 74}:
            raise ValueError(f'Shared map panel resource {number}: {sorted(owners)}')
        changes[number] = control_face(source_bitmap(data, number), number)

    surround = source_bitmap(data, 1438)
    if surround.size != (151, 331):
        raise ValueError('Unexpected direction and scale panel geometry')
    face = surround.copy()
    panel(face, (4, 4, 147, 327), 8, (23, 37, 56), (10, 20, 34), (72, 105, 139), (32, 49, 69))
    changes[1438] = face
    updated = replace_bitmaps(data, changes)
    if len(updated) != len(data) or index_layout(updated)[3] != shots:
        raise ValueError('A bitmap change affected native shot geometry or resource length')
    return updated


# Mozen.dll reads its own table and RGB565 surfaces from resource.rsc.
# The table positions below belong to the .061 archive, not to the NAVI GCF.
MOZEN_LIGHT = (
    ((247, 250, 255), (209, 226, 245), (116, 148, 183)),
    ((215, 237, 255), (152, 198, 235), (79, 133, 181)),
    ((202, 216, 233), (173, 191, 209), (103, 128, 154)),
)


def mozen_bitmap(data, slot):
    offset, length = unpack_from('>II', data, slot)
    signature, size, _, width, height, bits, pitch, key = unpack_from('<IIIHHHHI', data, offset)
    if signature != 0x1234abcd or size != length - 24 or bits != 16 or pitch & 1 or key != 0xf818:
        raise ValueError(f'Unknown Mozen bitmap at table entry {slot:#x}')
    raw = zlib.decompress(data[offset + 24:offset + length])
    if len(raw) != pitch * height or not 0 < width <= pitch // 2:
        raise ValueError(f'Invalid Mozen bitmap stride at {slot:#x}')
    words = array('H')
    words.frombytes(raw)
    return offset, length, pitch // 2, words, decode(words, width, height, pitch // 2)


def mozen_face(source, state, *, glyph=None, template=None, arrow=None):
    width, height = source.size
    top, bottom, outline = MOZEN_LIGHT[state]
    matte = (18, 32, 53) if template is not None else (255, 0, 197)
    image = Image.new('RGB', source.size, matte)
    draw = ImageDraw.Draw(image)
    for step in range(16):
        first = 1 + (height - 2) * step // 16
        last = (height - 2) * (step + 1) // 16
        tone = tuple((a * (15 - step) + b * step) // 15 for a, b in zip(top, bottom))
        draw.rectangle((1, first, width - 2, last), fill=tone)
    draw.rounded_rectangle((1, 1, width - 2, height - 2), radius=7, outline=outline)
    corner = Image.new('L', source.size)
    ImageDraw.Draw(corner).rounded_rectangle((1, 1, width - 2, height - 2), radius=7, fill=255)
    image = Image.composite(image, Image.new('RGB', source.size, matte), corner)
    if glyph:
        ink = source.crop(glyph)
        if template is not None:
            base = template.crop(glyph)
            values = [255 if max(abs(a-b) for a,b in zip(color, matte)) > 17 else 0
                      for color, matte in zip(ink.get_flattened_data(), base.get_flattened_data())]
        else:
            threshold = 96 if state == 1 else 135 if state == 2 else 96
            values = [255 if max(color) < threshold else 0 for color in ink.get_flattened_data()]
        mask = Image.new('L', ink.size)
        mask.putdata(values)
        image.paste(ink, glyph[:2], mask)
    if arrow is not None:
        x, y = width // 2, height // 2
        ink = (90, 117, 146) if state == 2 else (22, 48, 77)
        ImageDraw.Draw(image).polygon(((x, y + 7 * arrow),
                                      (x - 12, y - 6 * arrow), (x + 12, y - 6 * arrow)), fill=ink)
    return image


def mozen_backdrop(size, *, header):
    image = Image.new('RGB', size)
    draw = ImageDraw.Draw(image)
    width, height = size
    for y in range(height):
        if header and y == 80:
            tone = (47, 73, 102)
        elif header and y < 80:
            tone = (13, 26, 44)
        else:
            level = y * 7 // height
            tone = (14 + level, 28 + level, 45 + level * 2)
        draw.line((0, y, width - 1, y), fill=tone)
    if not header:
        draw.rectangle((0, 0, width - 1, height - 1), outline=(69, 98, 127))
    return image


def refresh_mozen(data):
    if len(data) != 1197075 or data[:16] != bytes.fromhex('1234abcd000004d40000000300000005'):
        raise ValueError('Expected the original .061 Mozen archive')
    result = bytearray(data)

    def replace(slot, transform):
        offset, length, pitch, words, source = mozen_bitmap(data, slot)
        artwork = transform(source)
        width, height = source.size
        if artwork.size != source.size:
            raise ValueError(f'Unexpected Mozen geometry at {slot:#x}')
        pixels = bitmap_words(artwork)
        for row in range(height):
            words[row * pitch:row * pitch + width] = pixels[row * width:(row + 1) * width]
        encoded = zlib.compress(words.tobytes(), 9)
        extent = length - 24
        if len(encoded) > extent:
            raise ValueError(f'Mozen bitmap {slot:#x} exceeds its fixed slot ({len(encoded)} > {extent})')
        result[offset + 24:offset + length] = encoded.ljust(extent, b'\0')

    for slot in (0x160, 0x168, 0x398, 0x5e0):
        replace(slot, lambda source: mozen_backdrop(source.size, header=source.width == 800))

    for index, slot in enumerate(range(0x850, 0x8c8, 8)):
        state = index % 3
        template = mozen_bitmap(data, 0x660 if state == 1 else 0x668)[4]
        replace(slot, lambda source: mozen_face(source, state, glyph=(36, 6, 142, 66), template=template))

    for slot, arrow in ((0x5f0, -1), (0x608, 1)):
        for state in range(3):
            replace(slot + state * 8, lambda source: mozen_face(source, state, arrow=arrow))

    for slot, state, glyph in (
        (0x190, 0, (15, 12, 62, 56)), (0x198, 1, (15, 12, 62, 56)),
        (0x678, 0, None), (0x680, 1, None),
        (0x6a8, 0, (40, 6, 87, 47)), (0x6b0, 1, (40, 6, 87, 47)), (0x6b8, 2, (40, 6, 87, 47)),
        (0x8c8, 0, None), (0x8d0, 1, None), (0x8d8, 1, None),
        (0x8e0, 0, (22, 5, 61, 43)), (0x8e8, 1, (22, 5, 61, 43)), (0x8f0, 2, (22, 5, 61, 43)),
    ):
        replace(slot, lambda source: mozen_face(source, state, glyph=glyph))
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path, help='Sealed renew-23 APP pair')
    parser.add_argument('output', type=Path, help='New directory for the updated APP pair')
    args = parser.parse_args()
    names = ('APP.hdr', 'APP.spd.000')
    header, payload = ((args.baseline / name).read_bytes() for name in names)
    expected = (
        'e9c2cefdd3d6ab25b0320ea46b5446ab3218a3f62e59d743a6024e5ef51b9f11',
        '472a7f67eb94c2f9bc3cd16a36c42432a1f8c9e244460b616408e51766a4962c',
    )
    if (sha256(header).hexdigest(), sha256(payload).hexdigest()) != expected:
        raise ValueError('The expected renew-23 baseline hash differs')
    members = dict(app_files(header, payload))
    nav = '/Application/NAVI/nfdNaviGui_lit.gcf'
    tpeg = '/Application/NAVI/resource.rsc'
    patches = {nav: refresh_panels(members[nav]), tpeg: refresh_mozen(members[tpeg])}
    pair = repack(header, payload, patches)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, data in zip(names, pair, strict=True):
        (args.output / name).write_bytes(data)
    print(json.dumps({'changed_members': sorted(patches),
                      'installed_logical_bytes_delta': 0,
                      'archive_bytes_delta': len(pair[1]) - len(payload),
                      'sha256': {name: sha256(data).hexdigest() for name, data in zip(names, pair)}},
                     indent=2))


if __name__ == '__main__':
    main()
