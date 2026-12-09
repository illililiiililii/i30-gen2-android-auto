"""Apply optical-size icon artwork to the sealed .061 native-HMI PC APP."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from PIL import Image, ImageDraw, ImageOps

from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS, NAV, PHONE,
    app_files, bitmap_layout, index_layout, repack, validate_output_scope,
)
from refine_gd13my_native_hmi import PAPER
from retheme_gd13my_native_layout import ART_IDS, panel, replace_bitmaps, source_bitmap
from retheme_gd13my_remaining_ui import DESTINATION, NAV_KEYS

BASELINE = (
    'a0f11f44b2ab8d9929f2fadb6d016e742532241dcaf7dd300015dd851833f03a',
    'adc5712a686d62c3ee7313ad2c2d99a20bcdef5e6130e607a66bb586e27ac480',
)
PALE = (238, 246, 255)
LIGHT_BLUE = (174, 222, 255)
INK = (18, 43, 70)
DISABLED = (130, 151, 176)
DARK_DISABLED = (64, 85, 109)
WARNING = (238, 107, 105)
BADGE = (
    ((44, 84, 123), (24, 53, 83), (93, 139, 181), (120, 166, 206)),
    ((53, 100, 145), (29, 63, 105), (136, 184, 227), (172, 211, 241)),
    ((36, 56, 76), (24, 39, 56), (73, 97, 123), (92, 115, 139)),
)
MAIN = {
    (0, 0): 'cancel-route', (1, 0): 'settings', (0, 1): 'route',
    (1, 1): 'flag', (0, 2): 'route-info', (1, 2): 'device',
}
DESTINATION_NAMES = {'poi': 'buildings', 'flag': 'recent', 'history': 'history'}
ADDRESS = {
    **{n: ('street-address', n == 2156) for n in range(2156, 2160)},
    **{n: ('street-search', n == 2160) for n in range(2160, 2164)},
    **{n: ('home', n == 2164) for n in range(2164, 2168)},
    **{n: ('parcel', n == 2168) for n in range(2168, 2171)},
    **{n: ('compass', n == 2172) for n in range(2172, 2176)},
    **{n: ('locate', n == 2176) for n in range(2176, 2180)},
    **{n: ('finish', n == 2180) for n in range(2180, 2184)},
    **{n: ('back', n == 2184) for n in range(2184, 2187)},
    2171: ('back', False),
}
# HUD labels remain native bitmaps. Restrict the replacement to the icon lane.
HUD = {
    1037: ('search', False, False), 1046: ('search', False, False),
    2033: ('search', True, False),
    1038: ('volume', False, False), 1039: ('volume', False, False),
    1040: ('buildings', False, False), 1041: ('buildings', False, False),
    1042: ('antenna', False, False), 1043: ('antenna', False, False),
    1044: ('pin', False, False), 1045: ('pin', False, False),
    1832: ('finish', False, False), 1837: ('finish', False, False),
    2141: ('antenna', False, True), 2142: ('volume', False, True),
    2143: ('volume', False, True), 2144: ('antenna', False, True),
}


def icon(image, name, center, size, color, *, warning=False):
    # Optical sizing and round endcaps are baked into RGB565 on the host.
    tile = Image.new('RGBA', (size * 4, size * 4))
    draw = ImageDraw.Draw(tile)
    unit = size * 4 / 24
    width = max(5, round(unit * (1.55 if size >= 30 else 1.9)))
    ink = (*color, 255)

    def point(at):
        return tuple(round(value * unit) for value in at)

    def stroke(*pts, fill=ink):
        pts = list(map(point, pts))
        draw.line(pts, fill=fill, width=width, joint='curve')
        radius = width / 2
        for x, y in pts:
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)

    def ring(x, y, radius):
        a, b = point((x - radius, y - radius)), point((x + radius, y + radius))
        draw.ellipse((*a, *b), outline=ink, width=width)

    def box(a, b, radius=2):
        draw.rounded_rectangle((*point(a), *point(b)), radius=round(radius * unit),
                               outline=ink, width=width)

    def fill(*pts):
        draw.polygon(list(map(point, pts)), fill=ink)

    def dotted(x, y):
        a, b = point((x - 1, y - 1)), point((x + 1, y + 1))
        draw.ellipse((*a, *b), fill=ink)

    def search(x=10, y=10, radius=5.5):
        ring(x, y, radius)
        stroke((x + radius * .72, y + radius * .72), (x + radius + 4, y + radius + 4))

    if name == 'search':
        search()
    elif name == 'home':
        stroke((3, 11), (12, 4), (21, 11))
        stroke((6, 10), (6, 20), (18, 20), (18, 10))
        stroke((10, 19), (10, 14), (14, 14), (14, 19))
    elif name == 'pin':
        ring(12, 9, 6)
        stroke((7, 12), (12, 20), (17, 12))
        dotted(12, 9)
    elif name == 'route-info':
        for y in (5, 12, 19):
            dotted(5, y)
            stroke((10, y), (20, y))
    elif name == 'route':
        ring(5, 18, 2.2)
        ring(19, 5, 2.2)
        stroke((8, 18), (14, 18), (16, 16), (16, 14), (14, 12), (10, 12),
               (8, 10), (8, 8), (10, 5), (16, 5))
    elif name in ('flag', 'finish'):
        stroke((5, 21), (5, 4), (19, 4), (16, 8), (19, 12), (5, 12))
        if name == 'finish':
            fill((8, 5), (11, 5), (11, 8), (8, 8))
            fill((11, 8), (14, 8), (14, 11), (11, 11))
    elif name == 'cancel-route':
        stroke((3, 18), (10, 4), (14, 11), (8, 14), (3, 18))
        ring(17.5, 16.5, 4.4)
        stroke((14.6, 13.6), (20.4, 19.4))
    elif name == 'settings':
        ring(12, 12, 6.8)
        ring(12, 12, 2.5)
        for a, b in (((12, 2), (12, 5)), ((12, 19), (12, 22)),
                     ((2, 12), (5, 12)), ((19, 12), (22, 12)),
                     ((5, 5), (7, 7)), ((17, 17), (19, 19)),
                     ((5, 19), (7, 17)), ((17, 7), (19, 5))):
            stroke(a, b)
    elif name in ('device', 'document', 'parcel'):
        box((5, 3), (19, 21))
        if name == 'device':
            stroke((8, 7), (16, 7), (16, 14), (8, 14), (8, 7))
            dotted(12, 18)
        elif name == 'document':
            stroke((8, 8), (16, 8))
            stroke((8, 12), (16, 12))
            stroke((8, 16), (13, 16))
        else:
            stroke((5, 10), (19, 10))
            stroke((12, 10), (12, 20))
    elif name == 'map':
        stroke((3, 6), (9, 4), (15, 6), (21, 4), (21, 18),
               (15, 20), (9, 18), (3, 20), (3, 6))
        stroke((9, 4), (9, 18))
        stroke((15, 6), (15, 20))
    elif name == 'phone':
        stroke((5, 4), (8, 4), (10, 8), (8, 10), (11, 14), (14, 16),
               (16, 14), (20, 16), (20, 20), (16, 20), (11, 18), (6, 13), (4, 8), (5, 4))
    elif name in ('recent', 'history'):
        ring(12, 12, 8.2)
        stroke((12, 7), (12, 12), (16, 14))
        if name == 'history':
            stroke((3, 6), (3, 10), (7, 9))
    elif name == 'buildings':
        stroke((4, 20), (4, 9), (10, 9), (10, 20), (10, 4), (20, 4), (20, 20), (4, 20))
        for x, y in ((7, 13), (14, 8), (17, 8), (14, 12), (17, 12), (14, 16), (17, 16)):
            dotted(x, y)
    elif name in ('street-address', 'street-search'):
        stroke((6, 20), (9, 4))
        stroke((12, 20), (15, 4))
        stroke((9, 10), (10, 7))
        stroke((8, 16), (9, 13))
        if name == 'street-search':
            search(17, 14, 3.4)
        else:
            stroke((17, 7), (20, 7))
            stroke((17, 11), (20, 11))
            stroke((17, 15), (20, 15))
    elif name in ('locate', 'compass', 'satellite'):
        if name == 'satellite':
            fill((11, 10), (14, 12), (11, 16), (8, 14))
            stroke((10, 11), (6, 7), (3, 10), (7, 14))
            stroke((13, 13), (17, 17), (20, 14), (16, 10))
            stroke((17, 7), (18, 5), (21, 4))
        else:
            ring(12, 12, 7)
            if name == 'compass':
                fill((15, 7), (13, 14), (8, 17), (10, 10))
            else:
                dotted(12, 12)
                for a,b in (((12, 2),(12, 5)), ((12,19),(12,22)),
                            ((2,12),(5,12)), ((19,12),(22,12))):
                    stroke(a,b)
    elif name == 'volume':
        stroke((3, 9),(7, 9),(12, 5),(12, 19),(7, 15),(3, 15),(3, 9))
        if not warning:
            stroke((15, 9),(17, 12),(15, 15))
            stroke((17, 6),(20, 9),(21, 12),(20, 15),(17, 18))
    elif name == 'antenna':
        stroke((12, 20),(12, 10),(7, 4),(17, 4),(12, 10))
        stroke((8, 20),(16, 20))
    elif name in ('left', 'right', 'down', 'up', 'page-up', 'page-down', 'back', 'backspace', 'enter'):
        if name in ('back', 'backspace'):
            stroke((4, 12), (20, 12))
            stroke((11, 5), (4, 12), (11, 19))
        elif name == 'enter':
            stroke((20, 6), (20, 15), (5, 15))
            stroke((10, 10), (5, 15), (10, 20))
        elif name in ('left', 'right'):
            a, b = (15, 8) if name == 'left' else (9, 16)
            stroke((a, 5), (b, 12), (a, 19))
        else:
            offsets = (-3, 4) if name.startswith('page') else (0,)
            for offset in offsets:
                wings, tip = (15, 8) if name.endswith('up') else (9, 16)
                stroke((5, wings + offset), (12, tip + offset), (19, wings + offset))
    elif name == 'play':
        fill((7, 4), (20, 12), (7, 20))
    elif name in ('previous', 'next'):
        # The OEM sheet has three 38-pixel states. Each state contains a
        # double chevron beside one bar, rather than two separate controls.
        reflect = 0 if name == 'previous' else 24

        def horizontal(x):
            return abs(reflect - x)

        stroke((horizontal(3), 6), (horizontal(3), 18))
        for start in (6, 13):
            fill((horizontal(start + 7), 5), (horizontal(start), 12),
                 (horizontal(start + 7), 19))
    elif name in ('radio', 'music', 'folder'):
        if name == 'radio':
            box((3, 9), (21, 20))
            stroke((5, 8), (17, 4))
            ring(15, 14, 2.6)
            stroke((6, 14), (9, 14))
        elif name == 'music':
            stroke((8, 17), (8, 6), (19, 4), (19, 14))
            ring(5.5, 17, 2.5)
            ring(16.5, 14, 2.5)
        else:
            stroke((3, 6), (10, 6), (13, 9), (21, 9), (20, 19), (4, 19), (3, 6))
    else:
        raise ValueError(f'Unknown GD13MY icon: {name}')
    if warning:
        stroke((16.5, 17.5), (21, 12.5), fill=(*WARNING, 255))
    p = tuple(round(value - size / 2) for value in center)
    cooked = tile.resize((size, size), Image.Resampling.LANCZOS)
    image.paste(cooked, p, cooked.getchannel('A'))


def clear(source, box):
    """Replace a baked mark in its existing opaque horizontal shade."""
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        row = [source.getpixel((x, y)) for x in range(3, source.width - 3)]
        colors = Counter(rgb for rgb in row if rgb not in ((255, 0, 197), (255, 0, 255)))
        if not colors:
            raise ValueError('Expected icon on an opaque control face')
        source.paste(colors.most_common(1)[0][0], (x0, y, x1, y + 1))


def badge(source, box, name, state, size):
    panel(source, box, 12 if size > 30 else 9, *BADGE[state])
    x0, y0, x1, y1 = box
    icon(source, name, ((x0 + x1) / 2, (y0 + y1) / 2), size,
         DISABLED if state == 2 else PALE)
    return source


def navigation(data):
    result = {}
    for position, groups in ART_IDS.items():
        for state, numbers in enumerate(groups):
            for n in numbers:
                src = source_bitmap(data, n)
                if src.size != (352, 84):
                    raise ValueError(f'Unexpected main icon cell: {n}')
                result[n] = badge(src, (21, 13, 78, 71), MAIN[position], state, 34)
    for _, _, _, states, name in DESTINATION:
        for state, n in enumerate(states):
            src = source_bitmap(data, n)
            colors = BADGE[state] if state != 1 else ((161, 209, 244), (91, 149, 197), (166, 215, 250), (200, 233, 255))
            panel(src, (13, 22, 56, 68), 10, *colors)
            icon(src, DESTINATION_NAMES.get(name, name), (34.5, 45), 28,
                 INK if state == 1 else DISABLED if state == 2 else PALE)
            result[n] = src
    for n, name, cx in ((184, 'satellite', 235), (185, 'satellite', 235),
                        (887, 'satellite', 235), (194, 'document', 52),
                        (195, 'document', 52), (891, 'document', 52)):
        src = source_bitmap(data, n)
        if src.size != (298, 108):
            raise ValueError(f'Unexpected system information icon cell: {n}')
        result[n] = badge(src, (cx - 23, 28, cx + 22, 73), name,
                          2 if n in (887, 891) else 1 if n in (185, 195) else 0, 27)
    for n, (name, disabled) in ADDRESS.items():
        src = source_bitmap(data, n)
        if src.size != (297, 67):
            raise ValueError(f'Unexpected native address icon cell: {n}')
        clear(src, (12, 12, 58, 54))
        icon(src, name, (37, 33), 34, DARK_DISABLED if disabled else INK)
        result[n] = src
    for n, (name, disabled, warning) in HUD.items():
        src = source_bitmap(data, n)
        if src.size != (107, 60):
            raise ValueError(f'Unexpected map toolbar icon cell: {n}')
        left = 59 if name == 'volume' else 65
        clear(src, (left, 9, 103, 51))
        icon(src, name, (84, 29), 35, DISABLED if disabled else PALE, warning=warning)
        result[n] = src
    for n, (state, name) in NAV_KEYS.items():
        if name is None:
            continue
        src = source_bitmap(data, n)
        x, y = src.width // 2, src.height // 2
        clear(src, (x - 17, y - 16, x + 17, y + 16))
        dark = n in (794, 795, 832, 796)
        color = (DISABLED if state == 2 else PALE) if dark else (DARK_DISABLED if state == 2 else INK)
        icon(src, name, (x, y), 29, color)
        result[n] = src
    return result


def strip_icons(source, frames, *, dark=False, opaque=False):
    image = source.copy()
    width, remainder = divmod(source.width, len(frames))
    if remainder:
        raise ValueError('Unexpected icon strip width')
    for j, (name, state) in enumerate(frames):
        if name is None:
            continue  # This frame is a native color-keyed blank.
        left = j * width
        stock = source.crop((left, 0, left + width, image.height))
        if opaque:
            top, bottom = PAPER[state][:2]
            frame = ImageOps.colorize(Image.linear_gradient('L').resize(stock.size), top, bottom)
        else:
            frame = stock.copy()
            clear(frame, (2, 2, width - 2, image.height - 2))
        x, y = width // 2, image.height // 2
        size = min(30, width - 3, image.height - 4)
        color = (DISABLED if state == 2 else LIGHT_BLUE if state == 0 else PALE) if dark else (DARK_DISABLED if state == 2 else INK)
        icon(frame, name, (x, y), size, color)
        if not opaque:
            keys = ((255, 0, 197), (255, 0, 255))
            mask = Image.frombytes('L', stock.size, bytes(255 if rgb in keys else 0
                                                         for rgb in stock.get_flattened_data()))
            frame.paste(stock, (0, 0), mask)
        image.paste(frame, (left, 0))
    return image


def entertainment(data, path):
    result = {}
    if path == PHONE:
        return {70: strip_icons(source_bitmap(data, 70), [('back', 0), ('back', 1)])}
    for n, name in {7: 'left', 8: 'down', 9: 'right', 10: 'up', 12: 'play',
                    16: 'left', 17: 'right', 142: 'page-up', 143: 'page-down',
                    160: 'back'}.items():
        count = 2 if n == 160 else 4 if n in (142, 143) else 3
        result[n] = strip_icons(source_bitmap(data, n), [(name, state) for state in range(count)], opaque=n != 160)
    for n, name in ((13, 'previous'), (14, 'next')):
        result[n] = strip_icons(source_bitmap(data, n), [(name, s) for s in range(3)], opaque=True)
    result[11] = strip_icons(source_bitmap(data, 11), [(None, 0), ('radio', 0), ('radio', 1)], dark=True)
    result[15] = strip_icons(source_bitmap(data, 15), [(None, 0), ('folder', 0), ('music', 0), ('music', 1)], dark=True)
    return result


def apply_family(data, path):
    index, count, base, shots = index_layout(data)
    art = navigation(data) if path == NAV else entertainment(data, path)
    for n, image in art.items():
        if not 0 <= n < count:
            raise ValueError(f'Unknown GCF icon resource {path}:{n}')
        entry = index + n * 20
        guid = data[entry:entry + 16]
        if path == AV and (n in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS)):
            raise ValueError(f'Icon overlaps protected camera assets: {n}')
        address = base + unpack_from('<I', data, entry + 16)[0]
        _, _, w, h, _ = bitmap_layout(data, address)
        if image.size != (w, h):
            raise ValueError(f'Changed native icon extent: {n}')
    output = replace_bitmaps(data, art)
    if len(output) != len(data) or output[:base] != data[:base]:
        raise ValueError(f'Changed native GCF layout: {path}')
    return output, sorted(art)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    hdr, volume = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in (hdr, volume)) != BASELINE:
        raise ValueError('Expected the sealed a3946d4 HMI APP')
    files = dict(app_files(hdr, volume))
    patches, receipts = {}, {}
    for path in (NAV, AV, PHONE):
        patches[path], receipts[path] = apply_family(files[path], path)
    package = repack(hdr, volume, patches)
    target.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(content)
    print(json.dumps({'icons': receipts, 'archive_delta': len(package[1]) - len(volume),
                      'sha256': {name: sha256(content).hexdigest()
                                 for name, content in zip(ARCHIVE_NAMES, package, strict=True)}}, indent=2))


if __name__ == '__main__':
    main()
