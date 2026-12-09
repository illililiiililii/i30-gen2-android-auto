"""Build the .061 second cockpit resource pass from the sealed 4d83c63 APP."""

import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into, unpack_from
import sys

from PIL import Image, ImageDraw

from retheme_gd13my_gcf import (
    ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS, NAV, PHONE,
    app_files, bitmap_layout, index_layout, repack, validate_output_scope,
)

BASE = (
    'b3827c424bc67289ccd976c82fe4f5ef9573ecfb8a9159f26c112712033a6d5d',
    'c5ba31229904b82a18e52252882fa14a765e381a27f9115e3800c19d71457467',
)
BOOT_WARNING = '/Application/bgNavi.bmp'
CANVAS = (10, 21, 34)
HEADER = (17, 33, 51)
PANEL = (23, 39, 59)
BORDER = (49, 72, 98)
TEXT = (224, 236, 248)
ACCENT = (113, 195, 245)
# Convert the original two WinCE color keys without substituting an alpha mask.
KEYS = {0xf818: (255, 0, 197), 0xf81f: (255, 0, 255)}
DARK = (
    (PANEL, BORDER, TEXT),
    ((34, 70, 109), ACCENT, (246, 250, 255)),
    ((16, 29, 44), (36, 54, 75), (140, 160, 184)),
    ((36, 80, 121), ACCENT, (246, 250, 255)),
)
# Native CE screen templates draw charcoal captions over these faces.
LIGHT = (
    ((167, 187, 207), (195, 214, 231), (13, 30, 48)),
    ((119, 189, 231), (189, 231, 252), (10, 27, 47)),
    ((131, 150, 169), (155, 174, 195), (62, 78, 96)),
    ((144, 207, 243), (210, 239, 254), (10, 27, 47)),
)
DESTINATION_SHOT = 9
# Offset, original event rectangle, new origin, sprite states, original glyph.
DESTINATION = (
    (0x1bcd, (35, 87, 255, 106, 4), (23, 88), (192, 193, 890), 'search'),
    (0x1e72, (0, 193, 255, 106, 7), (282, 88), (180, 181, 885), 'home'),
    (0x1cc3, (35, 299, 255, 106, 5), (541, 88), (182, 183, 886), 'poi'),
    (0x1a04, (290, 87, 220, 160, 2), (23, 188), (1251, 1252, 1250), 'pin'),
    (0x18cf, (510, 87, 255, 106, 1), (282, 188), (196, 197, 884), 'flag'),
    (0x2d0c, (545, 193, 255, 106, 45), (541, 188), (1261, 1259, 1260), 'history'),
    (0x1afa, (290, 247, 220, 160, 3), (23, 288), (1254, 1255, 1253), 'map'),
    (0x1fa7, (510, 299, 255, 106, 8), (282, 288), (1257, 1258, 1256), 'phone'),
)
ACTUAL_DESTINATION_STATES = {number: (state, icon) for _, _, _, states, icon in DESTINATION
                             for state, number in enumerate(states)}
# Arrow actions and hit regions stay where the native app expects them.
NAV_KEYS = {
    **{i: (state, glyph) for group, glyph in (
        ((794, 795, 832, 796), 'back'), ((45, 47, 49), 'down'),
        ((51, 53, 55), 'page-down'), ((57, 59, 61), 'page-up'),
        ((63, 65, 67), 'up'), ((1302, 1303, 1301), 'backspace'),
        ((1244, 1245, 1246), 'enter'), ((1427, 1428, 1426), 'left'),
        ((1430, 1425, 1429), 'right'), ((1289,), 'left'),
    ) for state, i in enumerate(group)},
    **{i: (state, None) for group, states in (
        ((4, 5), (0, 1)), ((8, 9, 10), (0, 1, 3)), ((11, 12, 13), (0, 1, 3)),
        ((25, 26), (0, 1)), ((28, 29), (0, 1)), ((32, 33), (0, 1)),
        ((36, 37), (0, 1)), ((38, 39, 40), (0, 1, 3)),
        ((203, 204), (0, 1)), ((805, 806), (0, 1)),
        ((812, 813, 814), (0, 1, 3)), ((838, 839), (0, 1)),
        ((1167, 1168, 1169), (0, 1, 3)), ((1203, 1204), (0, 1)),
        ((1220, 1221, 1219), (0, 1, 3)), ((1228, 1229, 1227), (0, 1, 3)),
        ((1230, 1231, 1232), (0, 1, 3)), ((1233, 1234, 1235), (0, 1, 3)),
        ((1236, 1237), (0, 1)), ((1239, 1240, 1238), (0, 1, 3)),
        ((1241, 1242, 1243), (0, 1, 3)), ((1248, 1249, 1247), (0, 1, 3)),
        ((1263, 1264, 1265), (0, 1, 2)), ((1266, 1267), (0, 1)),
        ((1268, 1269), (0, 0)), ((1295, 1296, 1294), (0, 1, 3)),
        ((1299, 1300, 1298), (0, 1, 3)), ((1305, 1306, 1304), (0, 1, 3)),
        ((1403, 1404, 1402), (0, 1, 3)), ((1406, 1407, 1405), (0, 1, 3)),
        ((1416, 1417, 1415), (0, 1, 3)), ((1419, 1420, 1418), (0, 1, 3)),
        ((1435, 1436, 1434), (0, 1, 3)), ((2068, 2069, 2070), (0, 1, 3)),
        ((1634, 1635, 1633), (0, 1, 3)), ((1637, 1638, 1636), (0, 1, 3)),
    ) for i, state in zip(group, states, strict=True)},
}
NAV_TABS = {1399: 0, 1400: 1, 1398: 3}
NAV_LIST = {0: 0, 1: 1, 2: 0, 3: 1, 145: 1, 146: 0, 201: 1, 202: 0,
            834: 0, 835: 1, 836: 3, 1016: 1, 1023: 0, 1170: 3, 1171: 0,
            1172: 1, 1446: 3, 1447: 0, 1448: 1, 1897: 3, 1898: 0, 1899: 1,
            2064: 3, 2065: 0, 2066: 1}
NAV_INPUT = {132, 136, 137, 142, 143, 144, 199, 200, 816, 817, 824, 867, 869,
             1006, 1205, 1206, 1280, 1281, 1297, 1401, 1413, 1414, 1421, 1424, 1431, 1432,
             1433, 1999, 2054, 2103}
# Keep the native HUD captions and indicators baked into these individual faces.
HUD = {
    1029: (0, 'locate'), 1030: (1, 'right'), 1031: (0, 'left'),
    1032: (1, 'left'), 1033: (0, 'right'), 1034: (1, 'scale'), 1035: (0, 'scale'),
    1037: (1, None), 1038: (0, None), 1039: (1, None), 1040: (0, None),
    1041: (1, None), 1042: (0, None), 1043: (1, None), 1044: (0, None),
    1045: (1, None), 1046: (0, None), 1091: (1, None), 1092: (2, None),
    1093: (3, None), 1094: (1, None), 1096: (0, 'clock'),
    1832: (1, None), 1837: (0, None), 2019: (2, 'left'), 2020: (2, 'right'),
    2033: (2, None),
    2141: (1, None), 2142: (0, None), 2143: (1, None), 2144: (0, None),
}
# Route preview, start, edit, waypoint, and route-condition actions get their
# own small dark faces. The native view supplies their caption and enabled state.
ROUTE_ACTIONS = {1457: 1, 1458: 0, 1460: 1, 1461: 2, 1462: 3,
                 1466: 0, 2071: 1, 2072: 0, 2090: 1, 2091: 0}
# The AV and phone code draws from horizontal state strips indexed by the same
# fixed frame widths. Render inside the original frame, including its gutters.
AV_ACTIONS = {
    52: 3, 53: 4, 54: 3, 55: 4, 56: 2, 57: 4, 58: 3, 59: 4, 60: 2,
    62: 2, 63: 4, 64: 4, 65: 4, 66: 3, 67: 4,
    123: 4, 126: 4, 130: 3, 136: 4, 137: 4, 138: 4, 139: 4, 141: 4,
    158: 3, 159: 3, 162: 3, 544: 4, 602: 4, 604: 4,
}
PHONE_ACTIONS = {
    38: 2, 40: 2, 41: 2, 42: 4, 43: 2, 45: 3, 47: 2, 48: 4,
    49: 2, 50: 2, 51: 4, 52: 2, 53: 4, 54: 3, 55: 4, 56: 3,
    57: 4, 58: 4, 59: 4, 60: 4, 61: 2, 62: 2, 63: 4, 64: 4,
    65: 4, 66: 3, 67: 4, 68: 4, 69: 4,
}
AV_BODY = {24: 'dmb', 25: 'list', 26: 'media', 155: 'media',
           163: 'list', 164: 'list', 167: 'dmb'}
PHONE_BODY = {1: 'media', 20: 'phone', 21: 'phone', 22: 'list',
              23: 'phone', 24: 'media', 25: 'list'}
RADIO_DIGITS = {552 + 3 * i: i + 1 for i in range(6)}
RADIO_PRESETS = {553 + 3 * i: i < 3 for i in range(6)}
SEGMENTS = {
    1: (2, 5), 2: (0, 2, 3, 4, 6), 3: (0, 2, 3, 5, 6),
    4: (1, 2, 3, 5), 5: (0, 1, 3, 5, 6), 6: (0, 1, 3, 4, 5, 6),
}


def decode(words, width, height, pitch):
    raw = Image.frombytes('RGB', (pitch, height), words.tobytes(), 'raw', 'BGR;16', 0, -1)
    return raw.crop((0, 0, width, height))


def rounded(draw, box, radius, fill, edge):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=edge)


def glyph(draw, name, x, y, ink, weight=3):
    def line(*points):
        draw.line([(x + a, y + b) for a, b in points], fill=ink, width=weight, joint='curve')

    def circle(a, b, r):
        draw.ellipse((x + a - r, y + b - r, x + a + r, y + b + r),
                     outline=ink, width=weight)

    if name == 'search':
        circle(-3, -3, 8)
        line((3, 3), (12, 12))
    elif name == 'home':
        line((-13, -1), (0, -12), (13, -1))
        line((-9, -3), (-9, 11), (9, 11), (9, -3))
        line((-3, 11), (-3, 4), (3, 4), (3, 11))
    elif name == 'poi':
        line((-12, 12), (-12, -6), (-3, -6), (-3, 12), (2, 12),
             (2, -12), (11, -12), (11, 12))
        line((-10, 1), (-6, 1))
        line((4, -5), (9, -5))
    elif name == 'pin':
        circle(0, -4, 8)
        line((-7, 0), (0, 13), (7, 0))
        circle(0, -4, 2)
    elif name == 'flag':
        line((-9, 12), (-9, -12), (12, -12), (6, -5), (12, 2), (-9, 2))
    elif name == 'history':
        circle(1, 0, 11)
        line((1, -7), (1, 1), (7, 4))
        line((-13, -6), (-10, 0), (-5, -4))
    elif name == 'map':
        line((-13, -9), (-4, -12), (4, -8), (13, -11), (13, 9),
             (4, 12), (-4, 8), (-13, 11), (-13, -9))
        line((-4, -11), (-4, 8))
        line((4, -8), (4, 11))
    elif name == 'phone':
        line((-11, -10), (-7, -13), (-1, -6), (-5, -1), (2, 6),
             (7, 2), (13, 8), (10, 12), (4, 12), (-4, 7), (-10, 0), (-11, -10))
    elif name == 'media':
        line((-2, 7), (-2, -11), (10, -9), (10, 3))
        circle(-7, 7, 5)
        circle(5, 4, 5)
    elif name == 'locate':
        circle(0, 0, 12)
        for a, b in (((0, -16), (0, -8)), ((0, 8), (0, 16)),
                     ((-16, 0), (-8, 0)), ((8, 0), (16, 0))):
            line(a, b)
        circle(0, 0, 3)
    elif name in ('left', 'right', 'up', 'down', 'page-up', 'page-down'):
        direction = name.split('-')[-1]
        for offset in ((-5, 5) if name.startswith('page') else (0,)):
            if direction in ('left', 'right'):
                sign = 1 if direction == 'left' else -1
                line((5 * sign, -9), (-5 * sign, 0), (5 * sign, 9))
            else:
                sign = 1 if direction == 'up' else -1
                line((-9, 5 * sign + offset), (0, -5 * sign + offset),
                     (9, 5 * sign + offset))
    elif name in ('back', 'backspace'):
        line((-2, -8), (-10, 0), (-2, 8))
        line((-10, 0), (10, 0))
    elif name == 'enter':
        line((-7, 3), (9, 3), (9, -7))
        line((-1, -3), (-7, 3), (-1, 9))


def transparent(source):
    color = source.getpixel((0, 0))
    return color if color in KEYS.values() else KEYS[0xf818]


def button(source, state, dark=False, icon=None, ink_rect=None):
    w, h = source.size
    bg, edge, ink = (DARK if dark else LIGHT)[state]
    result = Image.new('RGB', source.size, transparent(source))
    draw = ImageDraw.Draw(result)
    rounded(draw, (1, 1, w - 2, h - 2), min(9, h // 4), bg, edge)
    if icon:
        glyph(draw, icon, w // 2, h // 2, ink)
    if ink_rect is not None:
        keep_dark_ink(source, result, ink_rect, ink)
    return result


def keep_dark_ink(source, result, box, ink):
    pixels, remapped = source.load(), result.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b = pixels[x, y]
            if max(r, g, b) < 102 and max(r, g, b) - min(r, g, b) < 40:
                remapped[x, y] = ink


def heading(source):
    result = Image.new('RGB', source.size, HEADER)
    draw = ImageDraw.Draw(result)
    w, h = source.size
    # The native header strip has a black status aperture. Its extent is part
    # of the firmware composition, so preserve exact black spans.
    src = source.load()
    for y in range(h - 2):
        xs = [x for x in range(w) if src[x, y] == (0, 0, 0)]
        if xs:
            draw.line((min(xs), y, max(xs), y), fill=(0, 0, 0))
    draw.line((0, h - 1, w - 1, h - 1), fill=BORDER)
    return result


def footer(source):
    result = Image.new('RGB', source.size, HEADER)
    draw = ImageDraw.Draw(result)
    draw.line((0, 0, result.width - 1, 0), fill=BORDER)
    return result


def bitmap_words(updated):
    pixels = updated.transpose(Image.Transpose.FLIP_TOP_BOTTOM).get_flattened_data()
    return array('H', ((r >> 3) << 11 | (g >> 2) << 5 | (b >> 3) for r, g, b in pixels))


def well(source, bg=PANEL):
    result = Image.new('RGB', source.size, transparent(source))
    draw = ImageDraw.Draw(result)
    rounded(draw, (0, 0, source.width - 1, source.height - 1), 7, bg, BORDER)
    return result


def body(source, kind):
    w, h = source.size
    result = Image.new('RGB', source.size, CANVAS)
    draw = ImageDraw.Draw(result)
    if kind == 'media':
        rounded(draw, (230, 74, 569, h - 28), 15, (15, 28, 44), BORDER)
        glyph(draw, 'media', 400, 114, (65, 99, 136))
    elif kind == 'phone':
        rounded(draw, (25, 16, w - 26, h - 16), 14, (15, 29, 44), BORDER)
    elif kind == 'list':
        rounded(draw, (17, 10, w - 18, h - 12), 10, (13, 25, 40), BORDER)
    return result


def dialog(source, kind):
    w, h = source.size
    result = Image.new('RGB', source.size, transparent(source))
    draw = ImageDraw.Draw(result)
    rounded(draw, (0, 1, w - 1, h - 2), 14, PANEL, BORDER)
    draw.line((24, 62, w - 25, 62), fill=BORDER)
    color = (252, 178, 101) if kind == 'warning' else ACCENT
    draw.ellipse((w // 2 - 17, 13, w // 2 + 17, 47), outline=color, width=2)
    cx = w // 2
    if kind == 'question':
        draw.arc((cx - 6, 21, cx + 6, 32), 177, 460, fill=color, width=2)
        draw.line((cx, 32, cx, 34), fill=color, width=2)
        draw.ellipse((cx - 1, 37, cx + 1, 39), fill=color)
    else:
        dot = 39 if kind == 'warning' else 22
        draw.line((cx, 26, cx, 35), fill=color, width=2)
        draw.ellipse((cx - 1, dot - 1, cx + 1, dot + 1), fill=color)
    return result


def warning(source, boot=False):
    if source.size != (800, 480):
        raise ValueError('Unexpected safety screen size')
    result = Image.new('RGB', source.size, CANVAS)
    draw = ImageDraw.Draw(result)
    rounded(draw, (60, 39, 741, 384), 14, PANEL, BORDER)
    # Preserve every original warning glyph and its immediate background.
    body = (86, 65, 724, 367)
    result.paste(source.crop(body), body[:2])
    if boot:
        # The active consent button is drawn over this disabled background
        # by the native boot dialog. Its existing hit region stays centred.
        box = (337, 405, 465, 457)
        draw.rounded_rectangle(box, radius=8, fill=DARK[2][0], outline=DARK[2][1])
        old, new = source.load(), result.load()
        for y in range(414, 448):
            level = sum(old[349, y])
            for x in range(355, 447):
                if sum(old[x, y]) + 48 < level:
                    new[x, y] = DARK[2][2]
    return result


def boot_bitmap(data):
    if (data[:2] != b'BM' or unpack_from('<I', data, 10)[0] != 70
            or unpack_from('<iiHHI', data, 18) != (800, 480, 1, 16, 3)
            or unpack_from('<III', data, 54) != (0xf800, 0x7e0, 0x1f)
            or len(data) != 70 + 800 * 480 * 2):
        raise ValueError('Unexpected original WinCE boot warning bitmap')
    raw = array('H')
    raw.frombytes(data[70:])
    source = decode(raw, 800, 480, 800)
    return data[:70] + bitmap_words(warning(source, boot=True)).tobytes()


def loading_screen(source):
    result = Image.new('RGB', source.size, CANVAS)
    draw = ImageDraw.Draw(result)
    rounded(draw, (128, 111, 671, 367), 15, PANEL, BORDER)
    # The Korean waiting instruction and warning triangle are baked in.
    box = (225, 152, 574, 320)
    result.paste(source.crop(box), box[:2])
    return result


def route_banner(source):
    result = well(source)
    # The existing notice triangle is informational. Copy its foreground
    # pixels from the template and leave the live guidance text untouched.
    old, new = source.load(), result.load()
    for y in range(14, source.height - 14):
        for x in range(17, 98):
            r, g, b = old[x, y]
            if min(r, g, b) >= 105 or (r >= 160 and r - b >= 32):
                new[x, y] = r, g, b
    return result


def route_summary(source):
    result = well(source)
    draw = ImageDraw.Draw(result)
    for y in (42, 82):
        draw.line((8, y, source.width - 9, y), fill=BORDER)
    # S/N origin, heading, and small line symbols are stock route indicators.
    old, new = source.load(), result.load()
    for y in range(7, 37):
        for x in range(7, 100):
            r, g, b = old[x, y]
            if min(r, g, b) >= 105 or max(r, g, b) - min(r, g, b) >= 35:
                new[x, y] = r, g, b
    return result


def route_details(source):
    if source.size != (800, 480):
        raise ValueError('Unexpected native route-information backdrop')
    result = Image.new('RGB', source.size, CANVAS)
    draw = ImageDraw.Draw(result)
    draw.rectangle((0, 0, 799, 80), fill=HEADER)
    draw.line((0, 80, 799, 80), fill=BORDER)
    # The WinCE view places the road axis, directional symbols, and distance
    # text over these original rectangles.
    rounded(draw, (142, 89, 190, 469), 7, HEADER, BORDER)
    for top in (90, 219, 348):
        rounded(draw, (197, top, 611, top + 57), 8, PANEL, BORDER)
    return result


def destination(source, state, icon):
    result = Image.new('RGB', source.size, CANVAS)
    draw = ImageDraw.Draw(result)
    # The destination controller forces dark caption ink while pressed.
    bg, edge, ink = LIGHT[1] if state == 1 else DARK[state]
    rounded(draw, (1, 1, 217, 88), 11, bg, edge)
    badge = ((150, 207, 239), (150, 207, 239)) if state == 1 else ((34, 57, 84), edge)
    rounded(draw, (14, 25, 54, 65), 9, *badge)
    glyph(draw, icon, 34, 45, ink)
    return result


def address_action(source, number):
    state = (2, 0, 1, 3)[(number - 2156) % 4]
    return button(source, state, ink_rect=(12, 17, 55, 51))


def hud(source, state, icon):
    w, h = source.size
    if icon in ('left', 'right', 'locate'):
        return button(source, state, dark=True, icon=icon)
    result = button(source, state, dark=True)
    draw = ImageDraw.Draw(result)
    if icon == 'scale':
        draw.line((12, h - 17, w - 13, h - 17), fill=ACCENT, width=2)
        for x in (12, w - 13):
            draw.line((x, h - 22, x, h - 17), fill=ACCENT, width=2)
    elif icon != 'clock':
        old, new = source.load(), result.load()
        for y in range(8, h - 8):
            for x in range(5, w - 5):
                r, g, b = old[x, y]
                colorful = (b - r > 34 or r - b > 48) and max(r, g, b) >= 102
                if state == 2 and min(r, g, b) >= 59:
                    new[x, y] = DARK[2][2]
                elif min(r, g, b) >= 139 or colorful:
                    new[x, y] = (r, g, b)
    return result


def nav_resource(number, source):
    if number in ACTUAL_DESTINATION_STATES:
        return destination(source, *ACTUAL_DESTINATION_STATES[number])
    if number in NAV_KEYS:
        state, icon = NAV_KEYS[number]
        return button(source, state, dark=number in (794, 795, 832, 796), icon=icon)
    if number in NAV_TABS:
        state = NAV_TABS[number]
        result = button(source, state)
        if state == 3:
            ImageDraw.Draw(result).line((16, source.height - 5, source.width - 17, source.height - 5),
                                        fill=(26, 88, 140), width=3)
        return result
    if number in NAV_LIST:
        state = NAV_LIST[number]
        result = button(source, state)
        if state in (1, 3):
            ImageDraw.Draw(result).line((5, 11, 5, source.height - 12), fill=(24, 82, 135), width=3)
        return result
    if number in NAV_INPUT:
        if number in (1006, 1413, 1414, 1424, 1432):
            # These holders have runtime labels and may include a native row
            # divider. Replacing their backdrop keeps the labels in-place.
            return well(source, bg=(13, 28, 44))
        return well(source)
    if number in HUD:
        return hud(source, *HUD[number])
    if number in ROUTE_ACTIONS:
        return button(source, ROUTE_ACTIONS[number], dark=True)
    if number in (172, 173):
        return route_banner(source)
    if number in (1139, 1140, 1141):
        return route_summary(source)
    if number == 1322:
        return well(source)
    if number == 2044:
        return route_details(source)
    if number == 1028:
        return footer(source)
    if number in (584, 590):
        result = button(source, 0 if number == 584 else 3, dark=True)
        if number == 590:
            ImageDraw.Draw(result).line(((7, 15), (13, 21), (25, 10)), fill=TEXT, width=3)
        return result
    if number in (2079, 2083):
        result = well(source)
        glyph(ImageDraw.Draw(result), 'home', source.width // 2, 43, ACCENT)
        return result
    if 2156 <= number <= 2186:
        return address_action(source, number)
    if 2197 <= number <= 2199:
        w, h = source.size
        return button(source, (0, 1, 3)[number - 2197],
                      ink_rect=(3, 15, w - 3, h - 15))
    if number in (998,):
        return dialog(source, 'warning')
    if number == 1412:
        return warning(source)
    if number == 2045:
        # Province hit regions and the baked geographic boundaries remain exact.
        result = source.copy()
        result.paste(HEADER, (0, 0, 800, 73))
        ImageDraw.Draw(result).line((0, 73, 799, 73), fill=BORDER)
        return result
    return None


def digits(source, number):
    result = Image.new('RGB', source.size, transparent(source))
    for state in range(4):
        w = source.width // 4
        x, y = state * w + w // 2, source.height // 2
        draw = ImageDraw.Draw(result)
        ink = DARK[state][2]
        segments = (
            (-7, -13, 7, -13), (-7, -12, -7, -1), (7, -12, 7, -1),
            (-7, 0, 7, 0), (-7, 1, -7, 12), (7, 1, 7, 12), (-7, 13, 7, 13),
        )
        for i in SEGMENTS[number]:
            a, b, c, d = segments[i]
            draw.line((x + a, y + b, x + c, y + d), fill=ink, width=3)
    return result


def radio_preset(source, left):
    w, h = source.width // 4, source.height
    result = Image.new('RGB', source.size, transparent(source))
    draw = ImageDraw.Draw(result)
    for state, (bg, edge, _) in enumerate(DARK):
        x = state * w
        rounded(draw, (x + 10, 15, x + w - 11, h - 16), 12, bg, edge)
        badge = x + (w - 56 if left else 56)
        rounded(draw, (badge - 24, h // 2 - 24, badge + 24, h // 2 + 24),
                10, (36, 63, 93) if state != 2 else PANEL, edge)
    return result


def strip(source, count, icon=None):
    w, h = source.size
    if w % count:
        raise ValueError(f'Unexpected {count}-state strip size {source.size}')
    result = Image.new('RGB', source.size, transparent(source))
    width = w // count
    for state in range(count):
        box = state * width, 0, (state + 1) * width, h
        frame = source.crop(box)
        result.paste(button(frame, state, icon=icon), box[:2])
    return result


def service_list(source):
    result = strip(source, 4)
    step = source.width // 4
    draw = ImageDraw.Draw(result)
    for state in (1, 3):
        x = state * step + 5
        draw.line((x, 11, x, source.height - 12), fill=(24, 82, 135), width=3)
    return result


def service_arrow(source, icon):
    # AV blits each small arrow cell as an opaque RGB565 rectangle. The
    # final WinCE scanout exposed stale pixels when a key filled the cell.
    result = Image.new('RGB', source.size)
    draw = ImageDraw.Draw(result)
    w = source.width // 4
    for state in range(4):
        draw.rectangle((state * w, 0, (state + 1) * w - 1, source.height - 1), fill=LIGHT[state][0])
        glyph(draw, icon, state * w + w // 2, source.height // 2, LIGHT[state][2])
    return result


def entertainment_resource(path, number, source):
    if path == AV:
        if number in AV_BODY:
            return body(source, AV_BODY[number])
        if number in (32, 33, 34, 35, 153, 156):
            return footer(source)
        if number in (38, 39, 161):
            return heading(source)
        if number == 28:
            result = Image.new('RGB', source.size, CANVAS)
            draw = ImageDraw.Draw(result)
            # The native tuner places a variable-width frequency and its unit
            # across this area. Keep the upper band clear of the live digits.
            draw.line((34, 112, 185, 112), fill=BORDER)
            draw.line((34, 234, 185, 234), fill=BORDER)
            return result
        if number in (29, 31, 37):
            return Image.new('RGB', source.size, CANVAS)
        if 40 <= number <= 51:
            return radio_preset(source, number < 46) if number % 2 else digits(source, (number - 40) // 2 + 1)
        if number in RADIO_DIGITS:
            return digits(source, RADIO_DIGITS[number])
        if number in RADIO_PRESETS:
            return radio_preset(source, RADIO_PRESETS[number])
        if number in AV_ACTIONS:
            return strip(source, AV_ACTIONS[number])
        if number in (68, 538):
            return service_list(source)
        if number in (142, 143):
            return service_arrow(source, 'page-up' if number == 142 else 'page-down')
        if number == 112:
            result = well(source)
            ImageDraw.Draw(result).line((12, source.height // 2, source.width - 13, source.height // 2),
                                        fill=BORDER)
            return result
        if number == 160:
            return strip(source, 2, 'back')
        if number == 596:
            return loading_screen(source)
        if number == 382:
            return well(source)
        if number in (120, 121, 122, 591, 592, 593, 594, 595):
            return dialog(source, {120: 'warning', 122: 'warning', 593: 'question',
                                   594: 'warning', 595: 'question'}.get(number, 'info'))
        if number in (125, 497, 655):
            return well(source)
    else:
        if number in PHONE_BODY:
            return body(source, PHONE_BODY[number])
        if number in (27, 28, 29, 30, 31, 32):
            return footer(source)
        if number in (19, 34, 35, 36):
            return heading(source)
        if number in PHONE_ACTIONS:
            return strip(source, PHONE_ACTIONS[number])
        if number == 70:
            return strip(source, 2, 'back')
        if number in (0, 17, 18):
            return dialog(source, 'question' if number == 0 else 'info')
        if number in (37, 85, 86, 91):
            return well(source)
    return None


def retarget_destination(result, shot):
    base = unpack_from('<I', result, 20)[0]
    base += unpack_from('<I', result, 44 + DESTINATION_SHOT * 20 + 16)[0]
    # Caption records were identified by their size and embedding in each
    # control. Their localisation ID and state-dependent colors stay original.
    captions = (0x1c46, 0x1eeb, 0x1f28, 0x1d3c, 0x1a7d,
                0x1948, 0x1985, 0x2d85, 0x1b50, 0x2020)
    for offset, original, (x, y), _, _ in DESTINATION:
        if unpack_from('<hhHHI', shot, offset + 12) != original:
            raise ValueError('Unexpected destination event or bounds')
        pack_into('<hhHH', result, base + offset + 12, x, y, 220, 90)
    for offset in captions:
        if shot[offset:offset + 3] not in (b'\x09\x3a\0', b'\x09\x3c\0'):
            raise ValueError('Unexpected destination caption record')
        pack_into('<4I', result, base + offset + 7, 69, 19, 214, 72)
        pack_into('<I', result, base + offset + 27, 33)


def restyle(data, path):
    if sys.byteorder != 'little':
        raise ValueError('Expected little-endian RGB565 arrays')
    index, count, resources, shots = index_layout(data)
    result = bytearray(data)
    changed = []
    for number in range(count):
        entry = index + number * 20
        if path == AV:
            guid = data[entry:entry + 16]
            if number in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS):
                continue
        layout = bitmap_layout(data, resources + unpack_from('<I', data, entry + 16)[0])
        if layout is None:
            continue
        start, end, w, h, pitch = layout
        raw = array('H')
        raw.frombytes(data[start:end])
        source = decode(raw, w, h, pitch)
        updated = nav_resource(number, source) if path == NAV else entertainment_resource(path, number, source)
        if updated is None:
            continue
        if updated.size != (w, h):
            raise ValueError(f'Render geometry changed: {path}#{number}')
        # Preserve BMP pitch padding, non-pixel bytes and compressed APP length contracts.
        words = bitmap_words(updated)
        for row in range(h):
            raw[row * pitch:row * pitch + w] = words[row * w:(row + 1) * w]
        result[start:end] = raw.tobytes()
        changed.append(number)
    if path == NAV:
        retarget_destination(result, shots[DESTINATION_SHOT])
    if len(result) != len(data):
        raise ValueError(f'Installed allocation changed: {path}')
    return bytes(result), changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = validate_output_scope(args.output)
    header, payload = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if (sha256(header).hexdigest(), sha256(payload).hexdigest()) != BASE:
        raise ValueError('Expected the sealed 4d83c63 APP archive')
    members = dict(app_files(header, payload))
    patches, inventory = {}, {}
    for path in (NAV, AV, PHONE):
        patches[path], inventory[path] = restyle(members[path], path)
    patches[BOOT_WARNING] = boot_bitmap(members[BOOT_WARNING])
    pair = repack(header, payload, patches)
    output.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, pair, strict=True):
        (output / name).write_bytes(content)
    print(json.dumps({
        'resources': inventory,
        'installed_bytes_delta': 0,
        'compressed_bytes_delta': len(pair[1]) - len(payload),
        'package_sha256': {name: sha256(data).hexdigest()
                           for name, data in zip(ARCHIVE_NAMES, pair, strict=True)},
    }, indent=2))


if __name__ == '__main__':
    main()
