"""Original RGB565 artwork for the Android Auto entry in GD13MY's navigation menu."""

from math import hypot
from struct import pack_into


MENU_RECT = (295, 412, 210, 53)
TRANSPARENT = 0xf818


def rgb565(rgb):
    r, g, b = rgb
    return (int(r) >> 3) << 11 | (int(g) >> 2) << 5 | (int(b) >> 3)


def blend(start, end, amount):
    return tuple(a + (b - a) * amount for a, b in zip(start, end))


def stroke(x, y, start, end):
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    along = min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return hypot(x - ax - along * dx, y - ay - along * dy)


def paint_menu_button(state, title, font):
    """Render into the bitmap's bottom-up, DWORD-aligned WinCE surface."""
    _, _, width, height = MENU_RECT
    stride = (width * 2 + 3) & ~3
    pixels = bytearray(stride * height)
    # Original handset and turn-arrow pictogram.
    handset = (((24, 16), (34, 16)), ((22, 18), (22, 34)), ((24, 36), (32, 36)),
               ((24, 16), (22, 18)), ((22, 34), (24, 36)))
    turn = (((29, 31), (39, 21)), ((33, 21), (39, 21)), ((39, 21), (39, 27)))
    labels = []
    left = 57
    for letter in title:
        glyph = font[letter]
        occupied = max((6 - (bit & -bit).bit_length() for bit in glyph if bit), default=3)
        labels.append((left, left + occupied * 2, glyph))
        left += occupied * 2 + 2
    if left > width - 16:
        raise ValueError('Android Auto label exceeds the menu button interior')
    rim = {0: (126, 169, 229), 1: (21, 255, 255), 3: (152, 206, 255)}[state]
    light = {0: (32, 49, 80), 1: (84, 247, 250), 3: (48, 79, 123)}[state]
    shade = (0, 151, 167) if state == 1 else (4, 10, 21)
    text = (4, 22, 27) if state == 1 else (238, 243, 251)
    top = 20 if state == 1 else 19
    for y in range(height):
        row_offset = (height - 1 - y) * stride
        for x in range(width):
            distance = hypot(x - min(width - 26, max(26, x)), y - 26)
            if distance > 24:
                pixel = TRANSPARENT
            else:
                if distance > 23:
                    color = (13, 25, 46)
                elif distance > 21:
                    color = blend(rim, (42, 75, 123), y / 52)
                elif distance > 20:
                    color = (13, 22, 38)
                else:
                    color = blend(light, shade, min(1, max(0, (y - 7) / 30)))
                icon_radius = hypot(x - 29, y - 26)
                if icon_radius <= 18:
                    color = (9, 17, 31) if icon_radius > 17 else blend((105, 124, 154), (14, 30, 56), y / 52)
                    for segments, ink in ((handset, (235, 245, 255)), (turn, (99, 207, 255))):
                        alpha = max(0, min(1, 1.7 - min(stroke(x, y, a, b) for a, b in segments)))
                        color = blend(color, ink, alpha)
                if top <= y < top + 14:
                    for start, end, glyph in labels:
                        if start <= x < end and glyph[(y - top) // 2] & (16 >> ((x - start) // 2)):
                            color = text
                            break
                pixel = rgb565(color)
            pack_into('<H', pixels, row_offset + x * 2, pixel)
    return pixels
