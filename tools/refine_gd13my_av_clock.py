"""Shape the native FM/AM and DMB clock on the sealed .061 icon candidate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from PIL import Image, ImageDraw, ImageOps

from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, app_files, bitmap_layout, index_layout, repack, validate_output_scope,
)
from retheme_gd13my_native_layout import replace_bitmaps, source_bitmap

BASELINE = (
    'ff16dc554f0802ae18c49db7a220bce5bf43a2248486d907b2d0c3b3ab10ddef',
    '9a0569368c23b77a2ba3a1e0e579517440b98c2a56bb6cacf1b2940bc9a6f02e',
)
CLOCK_FACE = 382
CLOCK_KEY = (255, 0, 197)


def capsule_mask(size, box):
    scale = 4
    left, top, right, bottom = box
    mask = Image.new('L', (size[0] * scale, size[1] * scale))
    ImageDraw.Draw(mask).rounded_rectangle(
        (left * scale, top * scale, right * scale - 1, bottom * scale - 1),
        radius=(bottom - top) * scale // 2,
        fill=255,
    )
    return mask.resize(size, Image.Resampling.LANCZOS)


def update_clock(data):
    stock = source_bitmap(data, CLOCK_FACE)
    if stock.size != (192, 61) or stock.getpixel((0, 0)) != CLOCK_KEY:
        raise ValueError('Unexpected native AV clock face')

    gradient = Image.linear_gradient('L').resize(stock.size)
    face = ImageOps.colorize(gradient, (32, 57, 85), (16, 30, 51))
    rim = ImageOps.colorize(gradient, (105, 152, 194), (52, 80, 118))
    rim.paste(face, mask=capsule_mask(stock.size, (7, 6, 185, 55)))

    # The WinCE blit uses a binary RGB565 key. Keep it exact around the silhouette.
    mask = capsule_mask(stock.size, (6, 5, 186, 56)).point(lambda value: 255 if value >= 128 else 0)
    artwork = Image.new('RGB', stock.size, CLOCK_KEY)
    artwork.paste(rim, mask=mask)

    index, _, base, _ = index_layout(data)
    offset = base + unpack_from('<I', data, index + CLOCK_FACE * 20 + 16)[0]
    start, end, _, _, _ = bitmap_layout(data, offset)
    updated = replace_bitmaps(data, {CLOCK_FACE: artwork})
    if updated[:start] != data[:start] or updated[end:] != data[end:]:
        raise ValueError('Clock update modified bytes outside the native bitmap')
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    original = tuple((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in original) != BASELINE:
        raise ValueError('Expected the sealed 3bb0aa8 APP')

    files = dict(app_files(*original))
    package = repack(*original, {AV: update_clock(files[AV])})
    target.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(data)

    print(json.dumps({
        'changed_av_bitmap': CLOCK_FACE,
        'archive_delta': len(package[1]) - len(original[1]),
        'sha256': {name: sha256(data).hexdigest()
                   for name, data in zip(ARCHIVE_NAMES, package, strict=True)},
    }, indent=2))


if __name__ == '__main__':
    main()
