"""Unify the .061 map, AV clock and radio preset capsules."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from PIL import Image, ImageOps

from refine_gd13my_av_clock import CLOCK_FACE, CLOCK_KEY, capsule_mask
from refine_gd13my_native_hmi import RADIO, RADIO_FACES
from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, NAV, app_files, bitmap_layout, index_layout, repack, validate_output_scope,
)
from retheme_gd13my_native_layout import replace_bitmaps, source_bitmap

BASELINE = (
    '78e522356893c96a345f0e0e8efeaf335d7f92d2c53aa232cb6ea66ee9ad727e',
    '3e714797ad159aff0c75c2908a63f59b4b19d4f5dd2ac1fad8d5da34fc08265f',
)
MAP_CLOCK = 1096
MERIDIEM = (381, 383)
# The stock AV renderer blits an opaque 43x27 AM/PM image at (430, 27).
# Copy the corresponding clock underlay from the face anchored at (304, 8).
MERIDIEM_UNDERLAY = (126, 19, 169, 46)
MERIDIEM_INK = (180, 215, 244)
CLOCK_COLORS = ((32, 57, 85), (16, 30, 51), (105, 152, 194), (52, 80, 118))


def capsule(size, box, colors):
    left, top, right, bottom = box
    gradient = Image.linear_gradient('L').resize(size)
    surface = ImageOps.colorize(gradient, *colors[:2])
    rim = ImageOps.colorize(gradient, *colors[2:])
    rim.paste(surface, mask=capsule_mask(size, (left + 1, top + 1, right - 1, bottom - 1)))
    # The WinCE RGB565 blit needs exact keyed pixels outside the outer edge.
    mask = capsule_mask(size, box).point(lambda value: 255 if value >= 128 else 0)
    face = Image.new('RGB', size, CLOCK_KEY)
    face.paste(rim, mask=mask)
    return face


def map_clock(stock):
    if stock.size != (91, 41) or stock.getpixel((0, 0)) != CLOCK_KEY:
        raise ValueError('Unexpected native map clock face')
    return capsule(stock.size, (1, 1, 90, 40), CLOCK_COLORS)


def clock_letters(stock, face):
    if stock.size != (43, 27) or face.size != (192, 61):
        raise ValueError('Unexpected AV clock label geometry')
    label = face.crop(MERIDIEM_UNDERLAY)
    if CLOCK_KEY in label.get_flattened_data():
        raise ValueError('The AV clock label reaches the keyed edge')

    # Recover the OEM glyphs from the dark strokes in the old light label.
    # Exclude its frame and corners from the extraction.
    glyph = stock.crop((3, 4, 40, 23)).getchannel('B')
    shade = glyph.point(lambda blue: max(0, 255 - 3 * blue))
    mask = Image.new('L', stock.size)
    mask.paste(shade, (3, 4))
    label.paste(MERIDIEM_INK, (0, 0, label.width, label.height), mask)
    return label


def radio_presets(stock):
    if stock.size != (1020, 106) or stock.getpixel((0, 0)) != CLOCK_KEY:
        raise ValueError('Unexpected radio preset state strip')
    cell = (255, 106)
    result = Image.new('RGB', stock.size, CLOCK_KEY)
    for state, colors in enumerate(RADIO):
        # The firmware places the number and performs hit-testing independently.
        result.paste(capsule(cell, (10, 16, 244, 90), colors), (state * cell[0], 0))
    return result


def replace_pixels(data, replacements):
    index, count, base, _ = index_layout(data)
    updated = replace_bitmaps(data, replacements)
    if len(data) != len(updated):
        raise ValueError('Native resource size changed')
    intervals = []
    for number in replacements:
        if not 0 <= number < count:
            raise ValueError(f'Unknown native resource {number}')
        offset = base + unpack_from('<I', data, index + number * 20 + 16)[0]
        start, end, _, _, _ = bitmap_layout(data, offset)
        intervals.append((start, end))
    cursor = 0
    for start, end in sorted(intervals):
        if updated[cursor:start] != data[cursor:start]:
            raise ValueError('Native resource metadata or unselected pixels changed')
        cursor = end
    if updated[cursor:] != data[cursor:]:
        raise ValueError('Native resource trailer changed')
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    original = tuple((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in original) != BASELINE:
        raise ValueError('Expected the sealed 2bbd278 APP')

    files = dict(app_files(*original))
    av = files[AV]
    face = source_bitmap(av, CLOCK_FACE)
    av_art = {n: clock_letters(source_bitmap(av, n), face) for n in MERIDIEM}
    av_art.update({n: radio_presets(source_bitmap(av, n)) for n in RADIO_FACES})
    nav = files[NAV]
    package = repack(*original, {
        AV: replace_pixels(av, av_art),
        NAV: replace_pixels(nav, {MAP_CLOCK: map_clock(source_bitmap(nav, MAP_CLOCK))}),
    })
    target.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(data)
    print(json.dumps({
        'nav_bitmaps': [MAP_CLOCK],
        'av_bitmaps': sorted(av_art),
        'archive_delta': len(package[1]) - len(original[1]),
        'sha256': {name: sha256(data).hexdigest()
                   for name, data in zip(ARCHIVE_NAMES, package, strict=True)},
    }, indent=2))


if __name__ == '__main__':
    main()
