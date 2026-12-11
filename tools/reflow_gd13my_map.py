"""Rearrange the .061 map controls without changing the map renderer or commands."""

from struct import pack, pack_into, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps

from gd13my_raster_icons import paste_icon
from refine_gd13my_capsules import MAP_CLOCK, map_clock
from retheme_gd13my_gcf import index_layout
from retheme_gd13my_native_layout import panel, replace_bitmaps, source_bitmap


MAP_SHOTS = (11, 12, 13, 14)
KEY = (255, 0, 197)
# The variants use different event IDs for identical controls. Match their
# sealed rectangles and counts, and leave the event words and children intact.
TOOLBAR = (
    ((92, 419, 88, 60), (95, 419), (1, 1, 1, 1)),
    ((93, 423, 86, 52), (96, 423), (1, 1, 1, 1)),
    ((251, 419, 107, 60), (186, 419), (2, 2, 2, 2)),
    ((360, 419, 107, 60), (295, 419), (1, 1, 1, 1)),
    ((469, 419, 107, 60), (404, 419), (2, 2, 2, 2)),
    ((578, 419, 107, 60), (513, 419), (1, 1, 1, 1)),
    ((687, 419, 107, 60), (622, 419), (1, 1, 1, 1)),
    ((697, 419, 94, 60), (637, 419), (4, 4, 4, 4)),
    ((183, 419, 56, 60), (734, 419), (2, 2, 2, 2)),
    ((244, 425, 449, 50), (186, 425), (1, 1, 1, 1)),
)
BUTTON_COLORS = (
    ((34, 61, 89), (19, 37, 60), (88, 132, 169), (48, 78, 108)),
    ((55, 91, 126), (30, 60, 93), (146, 191, 225), (73, 116, 156)),
    ((30, 43, 56), (21, 31, 44), (57, 76, 94), (37, 53, 70)),
)


def relocate(data, shots, changed, page, old_rect, origin, count, event=None, kind=0x50):
    shot = shots[page]
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + page * 20)[0]
    rect = pack('<4H', *old_rect)
    positions = [
        at for at in range(12, len(shot) - 10)
        if shot[at:at + 8] == rect and shot[at - 8:at - 4] == bytes((0x80, 0, 0, kind))
    ]
    if len(positions) != count or (event is not None and unpack_from('<H', shot, positions[0] + 8)[0] != event):
        raise ValueError(f'Unexpected map control bounds in shot {page}: {old_rect}')
    for at in positions:
        pack_into('<2H', changed, start + at, *origin)


def button(size, state):
    artwork = Image.new('RGB', size, KEY)
    panel(artwork, (2, 3, size[0] - 2, size[1] - 4), 9, *BUTTON_COLORS[state])
    return artwork


def toolbar_art(data, font):
    def command(number, icon, caption, state, marked):
        stock = source_bitmap(data, number)
        if stock.size != (107, 60) or stock.getpixel((0, 0)) != KEY:
            raise ValueError(f'Unexpected map button asset {number}')
        artwork = button(stock.size, state)
        paste_icon(artwork, icon, (53, 20), 25, muted=state == 2)
        draw = ImageDraw.Draw(artwork)
        if marked:
            draw.line((61, 27, 67, 19), fill='#f18480', width=2)
        draw.text((53, 43), caption, font=font, anchor='mm',
                  fill='#a4b4c6' if state == 2 else '#f0f7ff')
        return artwork

    art = {}
    for numbers, symbol, label, states, marked in (
        ((1038, 1039), 'volume', '음량', (0, 1), False),
        ((2142, 2143), 'volume', '음량', (0, 1), True),
        ((1040, 1041), 'buildings', '주변시설', (0, 1), False),
        ((1042, 1043), 'antenna', 'TPEG', (0, 1), False),
        ((2144, 2141), 'antenna', 'TPEG', (0, 1), True),
        ((1044, 1045), 'pin', '지점등록', (0, 1), False),
        ((1046, 1037, 2033), 'search', '재탐색', (0, 1, 2), False),
    ):
        for number, state in zip(numbers, states, strict=True):
            art[number] = command(number, symbol, label, state, marked)
    for number, direction, state in ((1031, -1, 0), (1032, -1, 1), (1033, 1, 0), (1030, 1, 1)):
        artwork = button(source_bitmap(data, number).size, state)
        ImageDraw.Draw(artwork).line(((28 - 4 * direction, 21), (28 + 5 * direction, 30),
                                     (28 - 4 * direction, 39)), fill='#e5f3ff', width=3, joint='curve')
        art[number] = artwork
    art[MAP_CLOCK] = map_clock(source_bitmap(data, MAP_CLOCK))
    location = source_bitmap(data, 1036)
    if location.size != (449, 50):
        raise ValueError('Unexpected map location banner')
    banner = Image.new('RGB', location.size, '#182d43')
    panel(banner, (0, 0, 449, 50), 8, '#f0f5fa', '#d5e2ed', '#7797b1', '#f7fbff')
    art[1036] = banner
    # The four stock mode pairs combine a position marker with a maneuver,
    # road or list glyph. Keep their native symbols and existing state IDs.
    for base, pressed, disabled in ((1487, 1489, 2028), (1492, 1494, 2029),
                                    (1497, 1499, 2030), (1502, 1504, 2031)):
        for state, number in enumerate((base, pressed, disabled)):
            original = source_bitmap(data, number)
            if original.size != (94, 60):
                raise ValueError(f'Unexpected map guidance mode asset {number}')
            artwork = button(original.size, state)
            draw = ImageDraw.Draw(artwork)
            draw.ellipse((17, 20, 37, 40), fill='#152b43', outline='#6d9bbe')
            draw.polygon(((27, 22), (20, 36), (27, 32), (34, 36)),
                         fill='#ed8b85' if state != 2 else '#7b8ea5')
            glyph = source_bitmap(data, base).crop((49, 17, 77, 43)).convert('L')
            mask = glyph.point(lambda shade: max(0, min(255, (shade - 75) * 3)))
            artwork.paste('#9aabc0' if state == 2 else '#e0effd', (47, 17, 75, 43), mask)
            art[number] = artwork
    # These images sit beneath the OEM dynamic scale text and its unit.
    for number, state in ((1034, 0), (1035, 1)):
        artwork = button(source_bitmap(data, number).size, state)
        ImageDraw.Draw(artwork).line(((12, 39), (12, 44), (75, 44), (75, 39)), fill='#8dc4e9', width=2)
        art[number] = artwork
    matte = source_bitmap(data, 1028)
    if matte.size != (800, 63):
        raise ValueError('Unexpected map toolbar underlay')
    matte = ImageOps.colorize(Image.linear_gradient('L').resize(matte.size), '#192b41', '#0b1727')
    ImageDraw.Draw(matte).line((0, 0, 799, 0), fill='#466787')
    art[1028] = matte
    divider = source_bitmap(data, 1456)
    if divider.size != (4, 62):
        raise ValueError('Unexpected map group divider')
    divider = Image.new('RGB', divider.size, '#16273c')
    ImageDraw.Draw(divider).line((1, 9, 1, 50), fill='#365674')
    art[1456] = divider
    return art


def reflow_map(data):
    _, _, _, shots = index_layout(data)
    changed = bytearray(data)
    for rect, origin, counts in TOOLBAR:
        for page, count in zip(MAP_SHOTS, counts, strict=True):
            relocate(data, shots, changed, page, rect, origin, count)
    for page, favorite, clock, divider in zip(MAP_SHOTS, (280, 304, 258, 302), (279, 303, 63, 301),
                                              (314, 340, 311, 364), strict=True):
        relocate(data, shots, changed, page, (8, 6, 89, 56), (12, 8), 1, favorite)
        relocate(data, shots, changed, page, (7, 65, 91, 41), (191, 14), 1, clock)
        relocate(data, shots, changed, page, (244, 418, 4, 62), (182, 418), 1, divider, kind=0x58)
    result = replace_bitmaps(bytes(changed), toolbar_art(data, ImageFont.truetype('malgun.ttf', 15)))
    _, _, _, reordered = index_layout(result)
    if len(data) != len(result) or any(shots[i] != shot for i, shot in enumerate(reordered) if i not in MAP_SHOTS):
        raise ValueError('Map redesign changed resource sizes or unrelated controls')
    return result
