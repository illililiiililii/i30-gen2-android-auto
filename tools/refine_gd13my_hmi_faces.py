"""Refine native .061 HMI faces inside the approved capsules APP."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

from refine_gd13my_capsules import replace_pixels
from refine_gd13my_native_icons import DESTINATION_NAMES, MAIN, icon
from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS, NAV, PHONE,
    app_files, index_layout, repack, validate_output_scope,
)
from retheme_gd13my_native_layout import ART_IDS, DESTINATION, source_bitmap
from retheme_gd13my_remaining_ui import (
    AV_ACTIONS, AV_BODY, HUD, NAV_KEYS, NAV_LIST, NAV_TABS, PHONE_ACTIONS, PHONE_BODY, ROUTE_ACTIONS,
)

BASELINE = (
    '3a6f38159590ebba263d00af50feb2f36d2c72bfe676b03674082ec9ad20c347',
    'b507890f67089fbbbded079b5c6d268d44a29d151eef6599f91a0aaccde3b9b0',
)
# Top, bottom and rim. The native destination controller switches to dark ink on press.
NAVY = (
    ('#294c70', '#152d45', '#6691b7'), ('#20415f', '#11273e', '#9bc9ef'),
    ('#1c2b3a', '#172331', '#465c70'), ('#30587b', '#213d58', '#8ac9f5'),
)
PAPER = (
    ('#fafcfd', '#e2eaf0', '#aebecb'), ('#c4dced', '#b5cee2', '#5982a3'),
    ('#a7b5c1', '#9cabb9', '#8395a5'), ('#d5eafb', '#c7e1f4', '#5384a9'),
)
KEY = (255, 0, 197)


def gradient(size, colors):
    return ImageOps.colorize(Image.linear_gradient('L').resize(size), colors[0], colors[1])


def feature(background, box, radius, symbol, center, size, state, *, light_press=False, forward=False,
            raster=False):
    colors = PAPER[state] if state == 1 and light_press else NAVY[state]
    x, y, right, bottom = box
    extent = (right - x, bottom - y)
    face = gradient(extent, colors)
    rect = (0, 0, extent[0] - 1, extent[1] - 1)
    mask = Image.new('L', extent)
    ImageDraw.Draw(mask).rounded_rectangle(rect, radius, fill=255)
    ImageDraw.Draw(face).rounded_rectangle(rect, radius, outline=colors[2])
    background.paste(face, (x, y), mask)
    ink = (239, 248, 255)
    if state == 2:
        ink = (148, 168, 187)
    elif light_press and state == 1:
        ink = (25, 49, 73)
    if raster:
        from gd13my_raster_icons import paste_icon
        paste_icon(background, symbol, center, size, dark=light_press and state == 1, muted=state == 2)
    else:
        icon(background, symbol, center, size, ink)
    if forward and state != 2:
        cx, cy = right - 33, (y + bottom) // 2
        ImageDraw.Draw(background).line([(cx-3, cy-5), (cx+2, cy), (cx-3, cy+5)], fill=ink, width=2)
    return background


def control(source, states, *, dark=False, row=False):
    """Keep the stock keyed silhouette and native text lane in each strip cell."""
    width, rest = divmod(source.width, len(states))
    if rest:
        raise ValueError('Unexpected native strip width')
    out = source.copy()
    for index, state in enumerate(states):
        left = index * width
        frame = source.crop((left, 0, left + width, source.height))
        if frame.getpixel((0, 0)) != KEY:
            raise ValueError('Expected a keyed native control')
        mask = ImageChops.difference(frame, Image.new('RGB', frame.size, KEY))
        mask = ImageChops.lighter(ImageChops.lighter(mask.getchannel('R'), mask.getchannel('G')),
                                  mask.getchannel('B')).point(lambda p: 255 if p else 0)
        bounds = mask.getbbox()
        if not bounds:
            continue
        colors = (NAVY if dark else PAPER)[state]
        face = gradient(frame.size, colors)
        x, y, right, bottom = bounds
        draw = ImageDraw.Draw(face)
        draw.rounded_rectangle((x, y, right-1, bottom-1), min(9, frame.height//5), outline=colors[2])
        if state == 3:
            if row:
                draw.rounded_rectangle((x+5, y+7, x+8, bottom-8), 2, fill='#38729f')
            else:
                mark = min(48, width//3)
                draw.rectangle(((width-mark)//2, bottom-5, (width+mark)//2, bottom-3),
                               fill='#98d2ff' if dark else '#38729f')
        out.paste(face, (left, 0), mask)
    return out


def toolbar(source, state):
    """Replace broad blue face bands without painting over labels, icons or keys."""
    result = source.copy()
    ramp = gradient((1, source.height), NAVY[state])
    for y in range(2, source.height - 2):
        line = source.crop((0, y, source.width, y + 1))
        count, color = max(line.getcolors(), key=lambda item: item[0])
        r, g, b = color
        if count < source.width // 3 or not r < g < b:
            continue
        ink = ramp.getpixel((0, y))
        pixels = [ink if pixel == color else pixel for pixel in line.get_flattened_data()]
        line.putdata(pixels)
        result.paste(line, (0, y))
    return result


def body(source, kind):
    if source.size != (800, 327):
        raise ValueError('Unexpected media content region')
    surface = Image.new('RGB', source.size, '#101b29')
    draw = ImageDraw.Draw(surface)
    draw.line((0, 1, 799, 1), fill='#364b60')
    if kind in ('list', 'phone'):
        draw.rounded_rectangle((19, 14, 780, 312), 12, fill='#17283b', outline='#344b61')
    # Media captions use this entire lane for both playing and waiting states.
    return surface


def navigation(data):
    art = {}
    matte = source_bitmap(data, 973)
    for (col, row), groups in ART_IDS.items():
        x, y = 30 + 388*col, 88 + 93*row
        for state, numbers in enumerate(groups):
            tile = feature(matte.crop((x, y, x+352, y+84)), (0, 0, 352, 84), 21,
                           MAIN[col, row], (50, 42), 41, state, light_press=True, forward=True)
            art.update(dict.fromkeys(numbers, tile))
    for _, _, (x, y), states, symbol in DESTINATION:
        for state, n in enumerate(states):
            tile = feature(matte.crop((x, y, x+220, y+90)), (1, 1, 219, 89), 16,
                             DESTINATION_NAMES.get(symbol, symbol), (35, 45), 33,
                             state, light_press=True)
            art[n] = source_bitmap(data, n)
            art[n].paste(tile, (0, 0))
    system_tiles = ((46, (184, 185, 887), 'satellite', 235),
                    (455, (194, 195, 891), 'document', 52))
    for x, ids, symbol, cx in system_tiles:
        for state, n in enumerate(ids):
            art[n] = feature(matte.crop((x, 216, x+298, 324)), (3, 3, 292, 99), 17,
                             symbol, (cx, 51), 35, state, light_press=True)
    caption_keys = {n: state for n, (state, symbol) in NAV_KEYS.items() if symbol is None}
    for n, state in (caption_keys | NAV_LIST | NAV_TABS | ROUTE_ACTIONS).items():
        art[n] = control(source_bitmap(data, n), [state], dark=n in ROUTE_ACTIONS, row=n in NAV_LIST)
    for n, (state, _) in HUD.items():
        # Preserve the clock and the baked scale ruler, whose blue baseline spans most of one row.
        if n not in (1034, 1035, 1096):
            art[n] = toolbar(source_bitmap(data, n), state)
    return art


def entertainment(data, path):
    counts = AV_ACTIONS | {68: 4, 538: 4} if path == AV else PHONE_ACTIONS
    art = {n: control(source_bitmap(data, n), range(count), row=n in (68, 538))
           for n, count in counts.items()}
    for n, kind in (AV_BODY if path == AV else PHONE_BODY).items():
        if kind != 'dmb':
            art[n] = body(source_bitmap(data, n), kind)
    if path == AV:
        # Both side lanes are LCD RGB565 0x08a4. CE draws frequency and unit across the seam.
        art[28] = Image.new('RGB', (220, 327), (8, 20, 33))
        index, _, _, shots = index_layout(data)
        for n in art:
            guid = data[index + 20*n:index + 20*n + 16]
            if n in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS):
                raise ValueError(f'Protected camera asset {n}')
    return art


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    parts = tuple((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in parts) != BASELINE:
        raise ValueError('Expected the sealed 8676313 APP')
    files = dict(app_files(*parts))
    patches, coverage = {}, {}
    for path in (NAV, AV, PHONE):
        data = files[path]
        art = navigation(data) if path == NAV else entertainment(data, path)
        patches[path] = replace_pixels(data, art)
        index, _, _, shots = index_layout(data)
        coverage[path] = {'bitmaps': sorted(art), 'referencing_shots': [
            i for i, shot in enumerate(shots)
            if any(data[index+20*n:index+20*n+16] in shot for n in art)]}
    package = repack(*parts, patches)
    target.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(content)
    print(json.dumps({'coverage': coverage, 'archive_delta': len(package[1])-len(parts[1]),
                      'sha256': [sha256(part).hexdigest() for part in package]}, indent=2))


if __name__ == '__main__':
    main()
