"""Build the .061 native navy PC candidate from the verified 797c6b0 APP."""

import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

from PIL import ImageDraw

from retheme_gd13my_gcf import (
    AA_MENU_STATES, ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS,
    NAV, NAV_BUTTONS, PHONE, app_files, bitmap_layout, index_layout, repack,
    rgb565, validate_output_scope,
)
from retheme_gd13my_remaining_ui import (
    ACTUAL_DESTINATION_STATES, AV_ACTIONS, AV_BODY, BOOT_WARNING, BORDER, DARK,
    HEADER, HUD, LIGHT, NAV_INPUT, NAV_KEYS, NAV_LIST, NAV_TABS, PANEL,
    PHONE_ACTIONS, PHONE_BODY, RADIO_PRESETS, ROUTE_ACTIONS, bitmap_words, decode,
)

SEALED = (
    '059f25b1100c20b4ec115fe157852ad365cbd61b76b98dd3db6941dbe2801625',
    '83b6ceaf631364168e98719d162feae5a858802a6376e0766bb89a90a65ccecb',
)
# Keep the common opaque corner and chroma-key pixels. Native drawers use
# both opaque and keyed copies, sometimes within the same screen.
UNTOUCHED_WORDS = {0, 0x08a4, 0xf818, 0xf81f}
NAV_HEADER = {810, 973, 974, 975, 1028}
NAV_WELL = {998, 1322, 2044, 2079, 2083}
NAV_BUTTON = set(NAV_KEYS) | set(NAV_TABS) | set(NAV_LIST) | set(NAV_INPUT) | set(HUD) | set(ROUTE_ACTIONS) | {
    172, 173, 584, 590, 1139, 1140, 1141, *range(2156, 2187), 2197, 2198, 2199,
}
AV_HEADER = {32, 33, 34, 35, 38, 39, 153, 156, 161, 601}
AV_BUTTON = set(AV_ACTIONS) | set(RADIO_PRESETS) | set(range(41, 52, 2)) | {120, 121, 122, 125, 160, 382, 497, 591, 592, 593, 594, 595}
PHONE_HEADER = {19, 27, 28, 29, 30, 31, 32, 34, 35, 36}
PHONE_BUTTON = set(PHONE_ACTIONS) | {0, 17, 18, 37, 70, 85, 86, 91}


def ramp(source, top, bottom):
    return rgb565(*source), (top, bottom)


def palette(entries):
    return dict(entries)


def blend(top, bottom, pos, span):
    return rgb565(*(a + (b - a) * pos // span for a, b in zip(top, bottom, strict=True)))


HEADER_PALETTE = palette((
    ramp(HEADER, (25, 44, 74), (12, 24, 41)),
    ramp(BORDER, (62, 101, 146), (45, 74, 113)),
))
WELL_PALETTE = palette((
    ramp(PANEL, (27, 45, 72), (18, 30, 52)),
    ramp((15, 29, 44), (25, 41, 69), (13, 25, 44)),
    ramp((13, 25, 40), (22, 37, 61), (12, 22, 40)),
    ramp((13, 28, 44), (23, 39, 66), (13, 24, 43)),
    ramp(BORDER, (60, 85, 117), (47, 68, 97)),
))
DARK_PALETTE = WELL_PALETTE | palette((
    ramp(DARK[1][0], (42, 97, 163), (19, 50, 91)),
    ramp(DARK[2][0], (23, 38, 59), (16, 28, 45)),
    ramp(DARK[3][0], (41, 111, 177), (19, 59, 108)),
    ramp(DARK[1][1], (119, 202, 252), (52, 142, 219)),
    ramp((36, 63, 93), (66, 103, 145), (30, 53, 83)),
))
LIGHT_PALETTE = DARK_PALETTE | palette((
    # The firmware supplies charcoal captions on the light AV and NAV faces.
    ramp(LIGHT[0][0], (187, 208, 227), (133, 161, 190)),
    ramp(LIGHT[1][0], (153, 211, 248), (109, 170, 218)),
    ramp(LIGHT[2][0], (138, 158, 180), (112, 132, 154)),
    ramp(LIGHT[3][0], (158, 218, 254), (112, 185, 232)),
))
MAIN_PALETTE = palette((
    ramp((24, 41, 61), (39, 59, 87), (19, 33, 55)),
    ramp((41, 65, 92), (89, 123, 159), (49, 75, 111)),
    ramp((34, 58, 90), (77, 115, 159), (28, 52, 87)),
    ramp((36, 76, 126), (29, 98, 172), (15, 44, 83)),
    ramp((127, 189, 241), (148, 225, 255), (60, 154, 229)),
    ramp((44, 92, 147), (64, 149, 221), (25, 72, 130)),
    ramp((14, 27, 42), (28, 43, 65), (16, 27, 46)),
    ramp((26, 44, 63), (60, 82, 107), (38, 57, 83)),
    ramp((21, 39, 58), (43, 65, 92), (22, 38, 61)),
))
AA_PALETTE = palette((
    ramp((25, 65, 114), (38, 69, 111), (15, 36, 65)),
    ramp((83, 147, 204), (115, 174, 218), (51, 100, 157)),
    ramp((38, 102, 157), (50, 123, 198), (17, 57, 108)),
    ramp((125, 208, 247), (161, 231, 255), (61, 159, 230)),
    ramp((48, 98, 152), (80, 143, 200), (29, 75, 133)),
    ramp((22, 41, 63), (37, 55, 79), (17, 32, 54)),
    ramp((50, 71, 88), (72, 94, 119), (44, 66, 97)),
))

# Normal, pressed, disabled and selected. Each face has two gradient stops,
# an outline and an inset highlight. Some OEM renderers hard-code black ink.
CONSENT_DARK = (
    ((36, 85, 147), (17, 39, 77), (107, 176, 236), (159, 211, 251)),
    ((55, 120, 183), (24, 63, 115), (142, 213, 252), (194, 232, 255)),
    ((32, 54, 84), (17, 34, 59), (68, 109, 151), (106, 146, 188)),
    ((42, 105, 176), (21, 48, 94), (127, 203, 250), (185, 224, 252)),
)
CONSENT_LIGHT = (
    ((127, 183, 235), (77, 133, 190), (153, 203, 248), (201, 232, 255)),
    ((151, 209, 253), (88, 152, 214), (163, 219, 255), (217, 244, 255)),
    ((131, 159, 188), (99, 132, 166), (146, 178, 210), (177, 202, 227)),
    ((152, 212, 255), (85, 157, 222), (156, 221, 255), (216, 246, 255)),
)
CONSENT_WELLS = WELL_PALETTE | palette((
    ramp(PANEL, (27, 49, 81), (15, 30, 53)),
    ramp(BORDER, (73, 115, 163), (52, 81, 120)),
))
CONSENT_CONTROLS = CONSENT_WELLS | palette(
    ramp(source, *ends)
    for states, faces in ((DARK, CONSENT_DARK), (LIGHT, CONSENT_LIGHT))
    for (fill, border, _), (top, bottom, rim, inset) in zip(states, faces, strict=True)
    for source, ends in ((fill, (top, bottom)), (border, (inset, rim)))
)
CONSENT_MENU = MAIN_PALETTE | palette((
    ramp((24, 41, 61), *CONSENT_DARK[0][:2]),
    ramp((41, 65, 92), CONSENT_DARK[0][3], CONSENT_DARK[0][2]),
    ramp((36, 76, 126), *CONSENT_DARK[1][:2]),
    ramp((127, 189, 241), CONSENT_DARK[1][3], CONSENT_DARK[1][2]),
    ramp((14, 27, 42), *CONSENT_DARK[2][:2]),
    ramp((26, 44, 63), CONSENT_DARK[2][3], CONSENT_DARK[2][2]),
))


def recolor(words, width, height, pitch, shades, cool_focus=False):
    if shades.keys() & UNTOUCHED_WORDS:
        raise ValueError('Palette attempts to modify a compositing key or corner')
    # Work in the original frame. No new surfaces, new font or runtime gradient.
    for y in range(height):
        start = (height - y - 1) * pitch
        table = {word: blend(top, bottom, y, max(1, height - 1))
                 for word, (top, bottom) in shades.items()}
        if cool_focus:
            table[rgb565(41, 65, 92)] = blend((100, 186, 251), (50, 124, 205), y, height - 1)
            table[rgb565(24, 41, 61)] = blend((38, 73, 119), (17, 39, 70), y, height - 1)
        row = words[start:start + width]
        words[start:start + width] = array('H', (table.get(word, word) for word in row))


def warning_surround(words, width, height, pitch, *, boot=False):
    if (width, height, pitch) != (800, 480, 800):
        raise ValueError('Unexpected native warning geometry')
    old = decode(words, width, height, pitch)
    new = old.copy()
    draw = ImageDraw.Draw(new)
    frame = (59, 38, 742, 385)
    depth = (13, 22, 39)
    draw.rounded_rectangle(frame, radius=16, fill=depth, outline=(111, 153, 196), width=1)
    # Preserve the protected warning body and its glyphs. Extend the edge's
    # original underlay before fading into the new frame to avoid a hard seam.
    box = (86, 65, 724, 367)
    original, framed = old.load(), new.load()
    left, top, right, bottom = box
    for y in range(top - 14, bottom + 9):
        for x in range(left - 14, right + 14):
            sx = max(left, min(x, right - 1))
            sy = max(top, min(y, bottom - 1))
            distance = abs(sx - x) + abs(sy - y)
            if 0 < distance < 14:
                framed[x, y] = tuple((a * (14 - distance) + b * distance) // 14
                                     for a, b in zip(original[sx, sy], depth, strict=True))
    new.paste(old.crop(box), box[:2])
    if boot:
        # The native consent gate and viewer readiness probe share this band.
        new.paste(old.crop((0, 375, 800, 480)), (0, 375))
    return bitmap_words(new)


def resource_palette(path, number):
    if path == NAV:
        if number in NAV_BUTTONS:
            return MAIN_PALETTE
        if number in AA_MENU_STATES:
            return AA_PALETTE
        if number in NAV_HEADER:
            return HEADER_PALETTE
        if number in NAV_WELL:
            return WELL_PALETTE
        if number in ACTUAL_DESTINATION_STATES or number in NAV_BUTTON:
            return LIGHT_PALETTE
    elif path == AV:
        if number in AV_HEADER:
            return HEADER_PALETTE
        if number in AV_BODY or number in (28, 112, 163, 164, 167):
            return WELL_PALETTE
        if number in AV_BUTTON:
            return LIGHT_PALETTE
    elif path == PHONE:
        if number in PHONE_HEADER:
            return HEADER_PALETTE
        if number in PHONE_BODY:
            return WELL_PALETTE
        if number in PHONE_BUTTON:
            return LIGHT_PALETTE
    return None


def style_gcf(data, path, *, consent_faces=False):
    index, count, resource_start, shots = index_layout(data)
    themed = bytearray(data)
    changed, camera = [], []
    for number in range(count):
        entry = index + number * 20
        guid = data[entry:entry + 16]
        if path == AV and (number in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS)):
            camera.append(number)
            continue
        shades = resource_palette(path, number)
        warning = path == NAV and number == 1412
        if shades is None and not warning:
            continue
        offset = resource_start + unpack_from('<I', data, entry + 16)[0]
        layout = bitmap_layout(data, offset)
        if layout is None:
            continue
        start, end, width, height, pitch = layout
        words = array('H')
        words.frombytes(data[start:end])
        if warning:
            words = warning_surround(words, width, height, pitch)
        else:
            if consent_faces:
                if shades is LIGHT_PALETTE:
                    info_panel = path == NAV and number in NAV_INPUT
                    shades = CONSENT_WELLS if info_panel else CONSENT_CONTROLS
                elif shades is MAIN_PALETTE:
                    shades = CONSENT_MENU
                elif shades is WELL_PALETTE:
                    shades = CONSENT_WELLS
            recolor(words, width, height, pitch, shades, cool_focus=path == NAV and number == 209)
        pixels = words.tobytes()
        if pixels != data[start:end]:
            themed[start:end] = pixels
            changed.append(number)
    if not changed or len(themed) != len(data) or themed[:resource_start] != data[:resource_start]:
        raise ValueError(f'Unexpected GCF layout or empty visual changes: {path}')
    return bytes(themed), changed, camera


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = validate_output_scope(args.output)
    if sys.byteorder != 'little':
        raise ValueError('Expected little-endian RGB565 host')
    header, payload = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if (sha256(header).hexdigest(), sha256(payload).hexdigest()) != SEALED:
        raise ValueError('Expected the sealed 797c6b0 PC candidate')
    members = dict(app_files(header, payload))
    patches, inventory = {}, {}
    for path in (NAV, AV, PHONE):
        patches[path], changed, camera = style_gcf(members[path], path)
        inventory[path] = {'changed': changed, 'camera_preserved': camera}
    boot = members[BOOT_WARNING]
    if len(boot) != 70 + 800 * 480 * 2 or boot[:2] != b'BM' or unpack_from('<I', boot, 10)[0] != 70:
        raise ValueError('Unexpected boot BMP container')
    if unpack_from('<iiHHI', boot, 18) != (800, 480, 1, 16, 3) or unpack_from('<III', boot, 54) != (0xf800, 0x7e0, 0x1f):
        raise ValueError('Unexpected boot BMP format')
    words = array('H')
    words.frombytes(boot[70:])
    patches[BOOT_WARNING] = boot[:70] + warning_surround(words, 800, 480, 800, boot=True).tobytes()
    if len(members) != 125 or any(len(patches[path]) != len(members[path]) for path in patches):
        raise ValueError('Unexpected member list or installed size')
    pair = repack(header, payload, patches)
    output.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, pair, strict=True):
        (output / name).write_bytes(content)
    print(json.dumps({
        'resources': inventory,
        'installed_bytes_delta': 0,
        'compressed_bytes_delta': len(pair[1]) - len(payload),
        'package_sha256': {name: sha256(blob).hexdigest() for name, blob in zip(ARCHIVE_NAMES, pair, strict=True)},
    }, indent=2))


if __name__ == '__main__':
    main()
